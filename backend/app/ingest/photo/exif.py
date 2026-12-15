"""EXIF 추출 (CLAUDE.md 8.3-1). JPG/PNG/HEIC 지원.

반환 시각 규칙: taken_at_utc 는 naive UTC, local 은 촬영지 현지 시각(naive).
OffsetTimeOriginal 이 없으면 KST(+09:00)로 가정한다.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from PIL import Image, ImageOps

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:  # pragma: no cover
    pass

DEFAULT_OFFSET_MIN = 9 * 60

_TAG_DATETIME_ORIGINAL = 36867
_TAG_OFFSET_ORIGINAL = 36881
_TAG_DATETIME = 306
_TAG_MAKE = 271
_TAG_MODEL = 272
_EXIF_IFD = 0x8769
_GPS_IFD = 0x8825

_FILENAME_PATTERNS = [
    re.compile(r"(?P<y>20\d{2}|19\d{2})(?P<m>\d{2})(?P<d>\d{2})[_-]?(?P<H>\d{2})(?P<M>\d{2})(?P<S>\d{2})"),
    re.compile(
        r"(?P<y>20\d{2})-(?P<m>\d{2})-(?P<d>\d{2})[-_ ](?P<H>\d{2})[-_.](?P<M>\d{2})[-_.](?P<S>\d{2})"
    ),
    re.compile(r"(?P<y>20\d{2}|19\d{2})(?P<m>\d{2})(?P<d>\d{2})"),
    re.compile(r"(?P<y>20\d{2})-(?P<m>\d{2})-(?P<d>\d{2})"),
]


@dataclass
class PhotoMeta:
    taken_at_utc: datetime | None
    local: datetime | None
    tz_offset_minutes: int | None
    date_confidence: str  # high/medium/low
    lat: float | None
    lng: float | None
    device: str | None
    width: int
    height: int


def _ratio(v: Any) -> float:
    """EXIF 유리수: IFDRational(float 변환 가능) 또는 (분자, 분모) 튜플."""
    try:
        return float(v)
    except (TypeError, ValueError):
        num, den = v
        return float(num) / float(den) if den else 0.0


def _dms_to_deg(dms: object, ref: str | None) -> float | None:
    try:
        d, m, s = (_ratio(x) for x in dms)  # type: ignore[attr-defined]
    except (TypeError, ValueError):
        return None
    deg = d + m / 60 + s / 3600
    if ref and ref.upper() in ("S", "W"):
        deg = -deg
    return deg


def _parse_offset(s: str | None) -> int | None:
    if not s:
        return None
    m = re.match(r"^([+-])(\d{2}):?(\d{2})$", s.strip())
    if not m:
        return None
    sign = 1 if m.group(1) == "+" else -1
    return sign * (int(m.group(2)) * 60 + int(m.group(3)))


def date_from_filename(filename: str) -> datetime | None:
    for p in _FILENAME_PATTERNS:
        if m := p.search(filename):
            g = m.groupdict()
            try:
                return datetime(
                    int(g["y"]), int(g["m"]), int(g["d"]),
                    int(g.get("H") or 12), int(g.get("M") or 0), int(g.get("S") or 0),
                )  # fmt: skip
            except ValueError:
                continue
    return None


def extract_meta(data: bytes, filename: str, fallback_time_utc: datetime) -> PhotoMeta:
    img = Image.open(io.BytesIO(data))
    exif = img.getexif()
    exif_ifd = exif.get_ifd(_EXIF_IFD) if exif else {}
    gps = exif.get_ifd(_GPS_IFD) if exif else {}

    raw_dt = exif_ifd.get(_TAG_DATETIME_ORIGINAL) or exif.get(_TAG_DATETIME)
    offset = _parse_offset(exif_ifd.get(_TAG_OFFSET_ORIGINAL))
    local: datetime | None = None
    confidence = "low"
    if raw_dt:
        try:
            local = datetime.strptime(str(raw_dt).strip("\x00 "), "%Y:%m:%d %H:%M:%S")
            confidence = "high"
        except ValueError:
            local = None
    if local is None and (fn := date_from_filename(filename)):
        local, confidence = fn, "medium"

    if local is not None:
        off = offset if offset is not None else DEFAULT_OFFSET_MIN
        utc = local - timedelta(minutes=off)
    else:
        off = DEFAULT_OFFSET_MIN
        utc = fallback_time_utc
        local = utc + timedelta(minutes=off)

    lat = _dms_to_deg(gps.get(2), gps.get(1)) if gps.get(2) else None
    lng = _dms_to_deg(gps.get(4), gps.get(3)) if gps.get(4) else None
    if lat is not None and lng is not None and lat == 0 and lng == 0:
        lat = lng = None  # 일부 기기의 0,0 더미 값

    make = str(exif.get(_TAG_MAKE) or "").strip("\x00 ")
    model = str(exif.get(_TAG_MODEL) or "").strip("\x00 ")
    device = (model if model.startswith(make) else f"{make} {model}").strip() or None

    w, h = ImageOps.exif_transpose(img).size if exif else img.size
    return PhotoMeta(utc, local, off, confidence, lat, lng, device, w, h)


def make_thumbnail(data: bytes, size: int = 400) -> bytes:
    """400px WebP 썸네일. EXIF(GPS 포함)는 저장하지 않는다 (CLAUDE.md 8.3-3)."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    img.thumbnail((size, size))
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=80)  # exif 인자를 넘기지 않으므로 메타데이터 제거됨
    return buf.getvalue()


def dhash(data: bytes, size: int = 8) -> str:
    """중복 사진 감지용 difference hash (64bit hex)."""
    img = Image.open(io.BytesIO(data)).convert("L").resize((size + 1, size))
    px = list(img.tobytes())
    bits = 0
    for row in range(size):
        for col in range(size):
            left = px[row * (size + 1) + col]
            right = px[row * (size + 1) + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return f"{bits:016x}"
