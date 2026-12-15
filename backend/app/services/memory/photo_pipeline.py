"""사진 업로드 처리 (CLAUDE.md 8.3-1~3). Worker에서 실행, 멱등."""

from __future__ import annotations

import asyncio
import hashlib
import io
import zipfile
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.models import Photo, Place, Upload
from app.ingest.photo.exif import PhotoMeta, dhash, extract_meta, make_thumbnail
from app.ingest.photo.geocode import Geocoder, PlaceInfo
from app.schemas.upload import PHOTO_EXT
from app.services.uploads import safe_filename
from app.storage.s3 import ObjectStorage, space_prefix

log = get_logger(__name__)

MAX_ZIP_FILES = 5000
MAX_ZIP_UNCOMPRESSED = 8 * 1024**3
MAX_ZIP_RATIO = 200  # zip bomb 방어


def iter_zip_images(data: bytes) -> list[tuple[str, bytes]]:
    out: list[tuple[str, bytes]] = []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        infos = [
            i
            for i in zf.infolist()
            if not i.is_dir()
            and not i.filename.startswith("__MACOSX/")
            and not i.filename.rsplit("/", 1)[-1].startswith(".")
            and i.filename.lower().endswith(PHOTO_EXT)
        ]
        if len(infos) > MAX_ZIP_FILES:
            raise ValueError(f"ZIP 안의 사진은 최대 {MAX_ZIP_FILES}장까지 처리할 수 있습니다.")
        total = sum(i.file_size for i in infos)
        if total > MAX_ZIP_UNCOMPRESSED:
            raise ValueError("ZIP 압축 해제 용량이 너무 큽니다.")
        for i in infos:
            if i.compress_size and i.file_size / i.compress_size > MAX_ZIP_RATIO:
                raise ValueError("비정상적인 ZIP 파일입니다.")
            out.append((i.filename, zf.read(i)))
    return out


async def upsert_place(db: AsyncSession, info: PlaceInfo) -> Place:
    place = (
        await db.execute(select(Place).where(Place.lat_r == info.lat_r, Place.lng_r == info.lng_r))
    ).scalar_one_or_none()
    if place is None:
        place = Place(
            lat_r=info.lat_r,
            lng_r=info.lng_r,
            address=info.address,
            place_name=info.place_name,
            region_1depth=info.region_1depth,
            region_2depth=info.region_2depth,
            country=info.country,
            source=info.source,
        )
        db.add(place)
        await db.flush()
    return place


async def _process_one(
    db: AsyncSession,
    storage: ObjectStorage,
    geocoder: Geocoder | None,
    upload: Upload,
    key: str,
    filename: str,
    data: bytes,
    order: int,
    seen_hashes: set[str],
) -> bool:
    try:
        meta: PhotoMeta = await asyncio.to_thread(
            extract_meta, data, filename, upload.created_at + timedelta(seconds=order)
        )
        thumb = await asyncio.to_thread(make_thumbnail, data)
        h = await asyncio.to_thread(dhash, data)
    except Exception as exc:
        log.warning("photo.unreadable", upload_id=upload.id, error=type(exc).__name__)
        return False
    digest = hashlib.sha256(data).hexdigest()
    if digest in seen_hashes:
        return False  # 완전히 같은 파일의 중복 업로드
    seen_hashes.add(digest)
    thumb_key = key + ".thumb.webp"
    await storage.put(thumb_key, thumb, "image/webp")

    place_id = None
    if geocoder and meta.lat is not None and meta.lng is not None:
        place_id = (await upsert_place(db, await geocoder.reverse(meta.lat, meta.lng))).id

    photo = (
        await db.execute(select(Photo).where(Photo.space_id == upload.space_id, Photo.storage_key == key))
    ).scalar_one_or_none()
    if photo is None:
        photo = Photo(space_id=upload.space_id, upload_id=upload.id, storage_key=key)
        db.add(photo)
    photo.thumb_key = thumb_key
    photo.original_filename = filename[:255]
    photo.taken_at = meta.taken_at_utc
    photo.tz_offset_minutes = meta.tz_offset_minutes
    photo.date_confidence = meta.date_confidence
    photo.lat, photo.lng = meta.lat, meta.lng
    photo.place_id = place_id
    photo.device = (meta.device or "")[:100] or None
    photo.width, photo.height = meta.width, meta.height
    photo.hash_phash = h
    photo.content_sha256 = digest
    return True


async def process_photo_upload(
    db: AsyncSession, storage: ObjectStorage, geocoder: Geocoder | None, upload_id: int
) -> int | None:
    upload = await db.get(Upload, upload_id)
    if upload is None:
        return None
    try:
        data = await storage.get(upload.storage_key)
        if upload.kind == "zip":
            items = await asyncio.to_thread(iter_zip_images, data)
            entries = []
            for idx, (name, blob) in enumerate(items):
                key = f"{space_prefix(upload.space_id)}photos/{upload.id}/{idx:05d}_{safe_filename(name)}"
                await storage.put(key, blob, "application/octet-stream")
                entries.append((key, name.rsplit("/", 1)[-1], blob))
        else:
            entries = [(upload.storage_key, upload.original_filename, data)]
    except (ValueError, zipfile.BadZipFile) as exc:
        upload.status, upload.error_message = "failed", str(exc)[:500]
        await db.commit()
        return None

    existing_hashes = {
        h
        for h in (
            await db.execute(
                select(Photo.content_sha256).where(
                    Photo.space_id == upload.space_id, Photo.upload_id != upload.id
                )
            )
        ).scalars()
        if h
    }
    ok = 0
    for i, (key, name, blob) in enumerate(entries):
        if await _process_one(db, storage, geocoder, upload, key, name, blob, i, existing_hashes):
            ok += 1
        if i % 20 == 0:
            upload.progress = min(90, int(90 * (i + 1) / max(1, len(entries))))
            await db.commit()
    upload.status = "done" if ok or not entries else "failed"
    if not ok and entries:
        upload.error_message = "읽을 수 있는 새 사진이 없습니다 (중복이거나 손상된 파일)."
    upload.progress = 100
    await db.commit()
    log.info("photo.upload_done", upload_id=upload.id, processed=ok, total=len(entries))
    return upload.space_id
