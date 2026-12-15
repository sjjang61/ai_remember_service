"""EXIF/클러스터링 테스트 (CLAUDE.md 15.4): GPS 없는 사진, HEIC, 타임존 오프셋, 날짜 경계."""

from __future__ import annotations

import io
from datetime import datetime

import pytest
from PIL import Image

from app.ingest.photo.cluster import PhotoPoint, cluster_photos, haversine_km
from app.ingest.photo.exif import date_from_filename, extract_meta, make_thumbnail
from tests.photo_utils import make_photo

UPLOAD_TIME = datetime(2024, 1, 1, 0, 0)
JEJU = (33.3940, 126.2397)  # 협재해변 부근
SEOUL = (37.5665, 126.9780)


def test_exif_gps_and_offset() -> None:
    data = make_photo("2021:05:01 10:00:00", "+09:00", *JEJU)
    meta = extract_meta(data, "IMG_0001.JPG", UPLOAD_TIME)
    assert meta.date_confidence == "high"
    assert meta.local == datetime(2021, 5, 1, 10, 0)
    assert meta.taken_at_utc == datetime(2021, 5, 1, 1, 0)
    assert meta.tz_offset_minutes == 540
    assert meta.lat == pytest.approx(JEJU[0], abs=1e-4)
    assert meta.lng == pytest.approx(JEJU[1], abs=1e-4)
    assert meta.device == "TestMake Phone 1"


def test_exif_foreign_timezone_offset() -> None:
    meta = extract_meta(make_photo("2019:08:10 20:00:00", "-07:00"), "a.jpg", UPLOAD_TIME)
    assert meta.taken_at_utc == datetime(2019, 8, 11, 3, 0)
    assert meta.tz_offset_minutes == -420


def test_exif_without_offset_assumes_kst() -> None:
    meta = extract_meta(make_photo("2021:05:01 10:00:00", None), "a.jpg", UPLOAD_TIME)
    assert meta.taken_at_utc == datetime(2021, 5, 1, 1, 0)


def test_no_gps() -> None:
    meta = extract_meta(make_photo(), "a.jpg", UPLOAD_TIME)
    assert meta.lat is None and meta.lng is None


def test_filename_fallback_medium_confidence() -> None:
    meta = extract_meta(make_photo(when=None, offset=None), "IMG_20210503_151200.jpg", UPLOAD_TIME)
    assert meta.date_confidence == "medium"
    assert meta.local == datetime(2021, 5, 3, 15, 12)


def test_no_date_low_confidence_uses_upload_time() -> None:
    meta = extract_meta(make_photo(when=None, offset=None, fmt="PNG"), "scan.png", UPLOAD_TIME)
    assert meta.date_confidence == "low"
    assert meta.taken_at_utc == UPLOAD_TIME


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("KakaoTalk_20210503_151200123.jpg", datetime(2021, 5, 3, 15, 12)),
        ("Screenshot_2021-05-03-15-12-00.png", datetime(2021, 5, 3, 15, 12)),
        ("PXL_20210503_061200000.jpg", datetime(2021, 5, 3, 6, 12)),
        ("random.jpg", None),
    ],
)
def test_date_from_filename(name: str, expected: datetime | None) -> None:
    assert date_from_filename(name) == expected


def test_heic_supported() -> None:
    pillow_heif = pytest.importorskip("pillow_heif")
    img = Image.new("RGB", (32, 32), (10, 20, 30))
    buf = io.BytesIO()
    try:
        exif = Image.Exif()
        exif.get_ifd(0x8769)[36867] = "2022:01:02 03:04:05"
        img.save(buf, format="HEIF", exif=exif.tobytes())
    except Exception as exc:  # 인코더 미포함 빌드
        pytest.skip(f"HEIF encoder unavailable: {exc}")
    assert pillow_heif is not None
    meta = extract_meta(buf.getvalue(), "IMG_0001.HEIC", UPLOAD_TIME)
    assert meta.local == datetime(2022, 1, 2, 3, 4, 5)
    assert make_thumbnail(buf.getvalue())[:4] == b"RIFF"


def test_thumbnail_strips_exif_gps() -> None:
    thumb = make_thumbnail(make_photo("2021:05:01 10:00:00", "+09:00", *JEJU, size=(800, 600)))
    img = Image.open(io.BytesIO(thumb))
    assert img.format == "WEBP"
    assert max(img.size) <= 400
    assert not img.getexif().get_ifd(0x8825)


# ---- 클러스터링 ----


def _p(i: int, when: str, loc: tuple[float, float] | None) -> PhotoPoint:
    return PhotoPoint(i, datetime.fromisoformat(when), loc[0] if loc else None, loc[1] if loc else None)


def _home_photos(start_id: int = 100) -> list[PhotoPoint]:
    # 서울(생활권)에서 여러 날 찍은 사진 → home 판정 기준
    return [_p(start_id + d, f"2021-04-{d + 1:02d}T19:00", SEOUL) for d in range(5)]


def test_same_day_time_gap_splits() -> None:
    pts = [
        _p(1, "2021-05-01T10:00", SEOUL),
        _p(2, "2021-05-01T11:00", SEOUL),
        _p(3, "2021-05-01T18:00", SEOUL),
    ]
    events = cluster_photos(pts)
    assert [sorted(e.photo_ids) for e in events] == [[1, 2], [3]]


def test_date_boundary_splits_even_if_close_in_time() -> None:
    pts = [_p(1, "2021-05-01T23:50", SEOUL), _p(2, "2021-05-02T00:10", SEOUL)]
    assert len(cluster_photos(pts)) == 2


def test_spatial_split_dbscan_1km() -> None:
    far = (SEOUL[0] + 0.05, SEOUL[1])  # 약 5.5km
    pts = [_p(1, "2021-05-01T10:00", SEOUL), _p(2, "2021-05-01T10:30", far)]
    assert len(cluster_photos(pts)) == 2
    assert haversine_km(*SEOUL, *far) > 1


def test_photo_without_gps_joins_nearest_in_time() -> None:
    far = (SEOUL[0] + 0.05, SEOUL[1])
    pts = [_p(1, "2021-05-01T10:00", SEOUL), _p(2, "2021-05-01T10:40", far), _p(3, "2021-05-01T10:45", None)]
    events = cluster_photos(pts)
    groups = sorted(sorted(e.photo_ids) for e in events)
    assert groups == [[1], [2, 3]]


def test_trip_merge_consecutive_days_far_from_home() -> None:
    trip = [
        _p(1, "2021-05-01T10:00", JEJU),
        _p(2, "2021-05-02T10:00", (JEJU[0] + 0.1, JEJU[1] + 0.2)),
        _p(3, "2021-05-03T09:00", JEJU),
    ]
    events = cluster_photos(_home_photos() + trip)
    trip_events = [e for e in events if e.event_type == "trip"]
    assert len(trip_events) == 1
    assert sorted(trip_events[0].photo_ids) == [1, 2, 3]
    assert trip_events[0].start.date().isoformat() == "2021-05-01"
    assert trip_events[0].end.date().isoformat() == "2021-05-03"
    assert all(e.event_type == "daily" for e in events if e not in trip_events)


def test_day_trip_far_away_is_outing() -> None:
    events = cluster_photos(_home_photos() + [_p(1, "2021-05-01T10:00", JEJU)])
    assert [e.event_type for e in events if 1 in e.photo_ids] == ["outing"]


def test_cluster_key_is_stable() -> None:
    pts = [_p(1, "2021-05-01T10:00", SEOUL), _p(2, "2021-05-01T11:00", SEOUL)]
    assert cluster_photos(pts)[0].cluster_key == cluster_photos(list(reversed(pts)))[0].cluster_key
