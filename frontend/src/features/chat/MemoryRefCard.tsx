import { Link } from "react-router-dom";
import { Image as ImageIcon } from "lucide-react";
import { useMemoryEvent } from "@/features/memory/api";
import { EVENT_TYPE_LABEL, formatRange, seasonLabel } from "@/lib/format";

/** 답장과 관련 있다고 확인된 사진 — 말풍선 아래 인라인 (찾을 수 없으면 그리지 않음) */
export function MemoryPhotoCard({ spaceId, eventId, photoId }: { spaceId: number; eventId: number; photoId: number }) {
  const { data } = useMemoryEvent(spaceId, eventId);
  const photo = data?.photos.find((p) => p.id === photoId);
  if (!data || !photo) return null;
  return (
    <Link
      to={`/spaces/${spaceId}/memories/${eventId}`}
      className="block w-full max-w-xs overflow-hidden rounded-3xl bg-cream-100 text-warm-800 no-underline shadow-sm hover:no-underline"
    >
      <img src={photo.thumb_url ?? photo.url} alt={data.title} className="aspect-[16/10] w-full object-cover" />
      <p className="flex items-center gap-1.5 px-4 py-2 text-sm text-warm-600">
        <ImageIcon className="h-4 w-4" aria-hidden />
        사진 · {seasonLabel(data.start_at)}
      </p>
    </Link>
  );
}

/** 출처 보기 — 응답이 참조한 추억 카드 */
export function MemoryRefCard({ spaceId, eventId }: { spaceId: number; eventId: number }) {
  const { data } = useMemoryEvent(spaceId, eventId);
  if (!data) return null;
  const thumbs = data.photos.slice(0, 3);
  return (
    <Link
      to={`/spaces/${spaceId}/memories/${eventId}`}
      className="flex gap-3 rounded-2xl border border-cream-200 bg-cream-50 p-2.5 text-warm-800 no-underline hover:bg-rose-50/60 hover:no-underline"
    >
      {thumbs.length > 0 && (
        <div className="flex shrink-0 gap-1">
          {thumbs.map((p) => (
            <img key={p.id} src={p.thumb_url ?? p.url} alt="" className="h-14 w-14 rounded-2xl object-cover" />
          ))}
        </div>
      )}
      <div className="min-w-0">
        <p className="truncate font-medium">{data.title}</p>
        <p className="text-sm text-warm-600">
          {formatRange(data.start_at, data.end_at)} · {EVENT_TYPE_LABEL[data.event_type] ?? data.event_type}
          {data.place ? ` · ${data.place.label}` : ""}
        </p>
      </div>
    </Link>
  );
}
