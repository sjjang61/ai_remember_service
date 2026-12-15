import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useMemo } from "react";
import { MapContainer, Marker, Popup, TileLayer } from "react-leaflet";
import { Link } from "react-router-dom";
import { Alert, EmptyState, Spinner } from "@/components/ui/feedback";
import { useSpaceId } from "@/app/SpaceLayout";
import { useMemoryMap } from "@/features/memory/api";
import { MemoryTabs } from "@/features/memory/MemoryTabs";
import { errorMessage } from "@/lib/api";
import { EVENT_TYPE_LABEL, formatDate } from "@/lib/format";

// 번들러 환경에서 기본 마커 이미지 경로 문제를 피하기 위해 CSS 원형 마커 사용
const pinIcon = L.divIcon({
  className: "",
  html: '<span style="display:block;width:18px;height:18px;border-radius:9999px;background:#466178;border:3px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.3)"></span>',
  iconSize: [18, 18],
  iconAnchor: [9, 9],
});

export function MapPage() {
  const sid = useSpaceId();
  return (
    <div>
      <MemoryTabs spaceId={sid} />
      <h1 className="mb-4 text-2xl font-semibold">추억 지도</h1>
      <MapBody sid={sid} />
    </div>
  );
}

function MapBody({ sid }: { sid: number }) {
  const { data, isLoading, error } = useMemoryMap(sid);
  const bounds = useMemo(
    () => (data && data.length ? L.latLngBounds(data.map((p) => [p.lat, p.lng] as [number, number])).pad(0.2) : null),
    [data],
  );
  if (isLoading) return <Spinner />;
  if (error) return <Alert tone="warning">{errorMessage(error)}</Alert>;
  if (!data || !bounds) return <EmptyState title="지도에 표시할 추억이 없어요">위치 정보가 있는 사진을 올리면 지도에 표시돼요.</EmptyState>;
  return (
    <div className="overflow-hidden rounded-3xl border border-white/70 shadow-soft">
      <MapContainer bounds={bounds} style={{ height: "65vh", width: "100%" }} scrollWheelZoom aria-label="추억 지도">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {data.map((p) => (
          <Marker key={p.event_id} position={[p.lat, p.lng]} icon={pinIcon} title={p.title}>
            <Popup>
              <p className="font-semibold">{p.title}</p>
              <p>
                {formatDate(p.start_at)} · {EVENT_TYPE_LABEL[p.event_type] ?? p.event_type}
              </p>
              <Link to={`/spaces/${sid}/memories/${p.event_id}`}>추억 보기</Link>
            </Popup>
          </Marker>
        ))}
      </MapContainer>
      <ul className="sr-only">
        {data.map((p) => (
          <li key={p.event_id}>
            <Link to={`/spaces/${sid}/memories/${p.event_id}`}>
              {p.title} ({formatDate(p.start_at)})
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
