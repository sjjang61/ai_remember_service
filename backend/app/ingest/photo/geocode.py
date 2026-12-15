"""역지오코딩 (CLAUDE.md 8.3-2). Kakao Local(국내) → Nominatim(해외 fallback). 좌표 소수 4자리 키로 캐싱."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Protocol

import httpx

from app.core.logging import get_logger

log = get_logger(__name__)

KAKAO_BASE = "https://dapi.kakao.com/v2/local"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
# 장소명(POI) 후보 카테고리: 관광명소, 문화시설, 숙박
_POI_CATEGORIES = ("AT4", "CT1", "AD5")


@dataclass
class PlaceInfo:
    lat_r: float
    lng_r: float
    address: str | None
    place_name: str | None
    region_1depth: str | None
    region_2depth: str | None
    country: str | None
    source: str

    @property
    def label(self) -> str:
        parts = [p for p in (self.region_1depth, self.region_2depth) if p]
        if self.place_name:
            parts.append(self.place_name)
        return " ".join(parts) or (self.address or "알 수 없는 장소")


class Cache(Protocol):
    async def get(self, key: str) -> str | bytes | None: ...
    async def set(self, key: str, value: str, ex: int | None = None) -> object: ...


def round_coord(lat: float, lng: float) -> tuple[float, float]:
    return round(lat, 4), round(lng, 4)


class Geocoder:
    def __init__(
        self,
        kakao_key: str,
        user_agent: str,
        cache: Cache | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.kakao_key = kakao_key
        self.user_agent = user_agent
        self.cache = cache
        self.client = client or httpx.AsyncClient(timeout=10)

    async def reverse(self, lat: float, lng: float) -> PlaceInfo:
        lat_r, lng_r = round_coord(lat, lng)
        key = f"dasi_uri:geo:{lat_r:.4f}:{lng_r:.4f}"
        if self.cache:
            cached = await self.cache.get(key)
            if cached:
                return PlaceInfo(**json.loads(cached))
        info: PlaceInfo | None = None
        if self.kakao_key:
            try:
                info = await self._kakao(lat_r, lng_r)
            except httpx.HTTPError as exc:
                log.warning("geocode.kakao_failed", error=type(exc).__name__)
        if info is None:
            try:
                info = await self._nominatim(lat_r, lng_r)
            except httpx.HTTPError as exc:
                log.warning("geocode.nominatim_failed", error=type(exc).__name__)
        if info is None:
            info = PlaceInfo(lat_r, lng_r, None, None, None, None, None, "none")
        if self.cache and info.source != "none":
            await self.cache.set(key, json.dumps(asdict(info), ensure_ascii=False), ex=60 * 60 * 24 * 90)
        return info

    async def _kakao(self, lat: float, lng: float) -> PlaceInfo | None:
        headers = {"Authorization": f"KakaoAK {self.kakao_key}"}
        r = await self.client.get(
            f"{KAKAO_BASE}/geo/coord2address.json", params={"x": lng, "y": lat}, headers=headers
        )
        r.raise_for_status()
        docs = r.json().get("documents") or []
        if not docs:
            return None  # 국외 좌표
        doc = docs[0]
        road = doc.get("road_address") or {}
        addr = doc.get("address") or {}
        place_name = road.get("building_name") or None
        for code in _POI_CATEGORIES:
            pr = await self.client.get(
                f"{KAKAO_BASE}/search/category.json",
                params={
                    "category_group_code": code,
                    "x": lng,
                    "y": lat,
                    "radius": 300,
                    "sort": "distance",
                    "size": 1,
                },
                headers=headers,
            )
            if pr.status_code == 200 and (pd := pr.json().get("documents")):
                place_name = pd[0].get("place_name") or place_name
                break
        return PlaceInfo(
            lat, lng,
            road.get("address_name") or addr.get("address_name"),
            place_name or addr.get("region_3depth_name"),
            addr.get("region_1depth_name") or road.get("region_1depth_name"),
            addr.get("region_2depth_name") or road.get("region_2depth_name"),
            "대한민국", "kakao",
        )  # fmt: skip

    async def _nominatim(self, lat: float, lng: float) -> PlaceInfo | None:
        r = await self.client.get(
            NOMINATIM_URL,
            params={"format": "jsonv2", "lat": lat, "lon": lng, "accept-language": "ko", "zoom": 16},
            headers={"User-Agent": self.user_agent},
        )
        r.raise_for_status()
        data = r.json()
        if "error" in data:
            return None
        a = data.get("address", {})
        return PlaceInfo(
            lat, lng,
            data.get("display_name"),
            data.get("name") or a.get("tourism") or a.get("attraction") or a.get("suburb"),
            a.get("state") or a.get("province") or a.get("city"),
            a.get("city") or a.get("county") or a.get("town"),
            a.get("country"), "nominatim",
        )  # fmt: skip
