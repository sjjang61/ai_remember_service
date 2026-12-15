"""추억 이벤트 클러스터링 (CLAUDE.md 8.3-4).

1차: 시간 — 같은 현지 날짜 & 4시간 이상 공백 시 분리
2차: 공간 — DBSCAN(haversine, eps≈1km)
3차: 연속된 날짜 + 집에서 원거리 → "여행(trip)" 이벤트로 병합
"""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np
from sklearn.cluster import DBSCAN

EARTH_KM = 6371.0088
TIME_GAP = timedelta(hours=4)
SPATIAL_EPS_KM = 1.0
HOME_EPS_KM = 2.0
OUTING_KM = 5.0
TRIP_KM = 50.0


@dataclass
class PhotoPoint:
    id: int
    local_time: datetime
    lat: float | None = None
    lng: float | None = None


@dataclass
class EventCluster:
    photo_ids: list[int]
    start: datetime
    end: datetime
    center_lat: float | None
    center_lng: float | None
    event_type: str = "daily"
    days: set[datetime] = field(default_factory=set)

    @property
    def cluster_key(self) -> str:
        return hashlib.sha256(",".join(map(str, sorted(self.photo_ids))).encode()).hexdigest()


def haversine_km(a_lat: float, a_lng: float, b_lat: float, b_lng: float) -> float:
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lng - a_lng)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(h))


def _dbscan_labels(points: list[PhotoPoint], eps_km: float) -> list[int]:
    coords = np.radians(np.array([[p.lat, p.lng] for p in points], dtype=float))
    model = DBSCAN(eps=eps_km / EARTH_KM, min_samples=1, metric="haversine", algorithm="ball_tree")
    return [int(x) for x in model.fit_predict(coords)]


def _center(points: list[PhotoPoint]) -> tuple[float | None, float | None]:
    geo = [p for p in points if p.lat is not None and p.lng is not None]
    if not geo:
        return None, None
    return sum(p.lat for p in geo) / len(geo), sum(p.lng for p in geo) / len(geo)  # type: ignore[misc]


def split_by_time(points: list[PhotoPoint]) -> list[list[PhotoPoint]]:
    groups: list[list[PhotoPoint]] = []
    for p in sorted(points, key=lambda x: (x.local_time, x.id)):
        if groups:
            last = groups[-1][-1]
            if p.local_time.date() == last.local_time.date() and p.local_time - last.local_time < TIME_GAP:
                groups[-1].append(p)
                continue
        groups.append([p])
    return groups


def split_by_space(group: list[PhotoPoint]) -> list[list[PhotoPoint]]:
    geo = [p for p in group if p.lat is not None and p.lng is not None]
    if len(geo) <= 1:
        return [group]
    labels = _dbscan_labels(geo, SPATIAL_EPS_KM)
    clusters: dict[int, list[PhotoPoint]] = {}
    for p, lab in zip(geo, labels, strict=True):
        clusters.setdefault(lab, []).append(p)
    # GPS 없는 사진은 시간상 가장 가까운 GPS 사진의 클러스터로
    label_of = {p.id: lab for p, lab in zip(geo, labels, strict=True)}
    for p in group:
        if p.lat is None or p.lng is None:
            nearest = min(geo, key=lambda g: abs((g.local_time - p.local_time).total_seconds()))
            clusters[label_of[nearest.id]].append(p)
    return [sorted(c, key=lambda x: x.local_time) for c in clusters.values()]


def find_home(points: list[PhotoPoint]) -> tuple[float, float] | None:
    """사진이 가장 많이 찍힌 장소(서로 다른 날짜 수 기준)를 '생활권'으로 본다."""
    geo = [p for p in points if p.lat is not None and p.lng is not None]
    if len(geo) < 2:
        return None
    labels = _dbscan_labels(geo, HOME_EPS_KM)
    days_per_label: dict[int, set[object]] = {}
    for p, lab in zip(geo, labels, strict=True):
        days_per_label.setdefault(lab, set()).add(p.local_time.date())
    if len(days_per_label) < 2:
        return None
    best = max(days_per_label, key=lambda lab: len(days_per_label[lab]))
    members = [p for p, lab in zip(geo, labels, strict=True) if lab == best]
    lat, lng = _center(members)
    assert lat is not None and lng is not None
    return lat, lng


def cluster_photos(points: list[PhotoPoint]) -> list[EventCluster]:
    if not points:
        return []
    raw: list[EventCluster] = []
    for tg in split_by_time(points):
        for sg in split_by_space(tg):
            lat, lng = _center(sg)
            raw.append(
                EventCluster(
                    [p.id for p in sg], sg[0].local_time, sg[-1].local_time, lat, lng,
                    days={datetime.combine(p.local_time.date(), datetime.min.time()) for p in sg},
                )
            )  # fmt: skip
    raw.sort(key=lambda e: e.start)

    home = find_home(points)
    for e in raw:
        if home and e.center_lat is not None and e.center_lng is not None:
            d = haversine_km(home[0], home[1], e.center_lat, e.center_lng)
            e.event_type = "trip" if d >= TRIP_KM else ("outing" if d >= OUTING_KM else "daily")

    # 연속된 날짜의 원거리 이벤트 병합
    merged: list[EventCluster] = []
    for e in raw:
        prev = merged[-1] if merged else None
        if (
            prev is not None
            and prev.event_type == "trip"
            and e.event_type == "trip"
            and (e.start.date() - prev.end.date()).days <= 1
            and prev.center_lat is not None
            and e.center_lat is not None
            and haversine_km(prev.center_lat, prev.center_lng, e.center_lat, e.center_lng) < 300  # type: ignore[arg-type]
        ):
            n_prev, n_e = len(prev.photo_ids), len(e.photo_ids)
            prev.center_lat = (prev.center_lat * n_prev + e.center_lat * n_e) / (n_prev + n_e)
            prev.center_lng = (prev.center_lng * n_prev + e.center_lng * n_e) / (n_prev + n_e)  # type: ignore[operator]
            prev.photo_ids += e.photo_ids
            prev.end = max(prev.end, e.end)
            prev.days |= e.days
            continue
        merged.append(e)
    # 당일치기 원거리는 trip이 아니라 outing
    for e in merged:
        if e.event_type == "trip" and len(e.days) == 1:
            e.event_type = "outing"
    return merged


def dominant(values: list[str]) -> str | None:
    vals = [v for v in values if v]
    return Counter(vals).most_common(1)[0][0] if vals else None
