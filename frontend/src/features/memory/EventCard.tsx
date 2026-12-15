import { Link } from "react-router-dom";
import { Badge } from "@/components/ui/feedback";
import { EVENT_TYPE_LABEL, formatRange } from "@/lib/format";
import type { MemoryEventRead } from "@/lib/types";

export function EventCard({ spaceId, event }: { spaceId: number; event: MemoryEventRead }) {
  return (
    <Link
      to={`/spaces/${spaceId}/memories/${event.id}`}
      className="surface flex gap-4 p-3 text-warm-800 no-underline hover:no-underline hover:shadow-float"
    >
      {event.cover_thumb_url ? (
        <img src={event.cover_thumb_url} alt="" className="h-24 w-24 shrink-0 rounded-2xl object-cover" />
      ) : (
        <div className="h-24 w-24 shrink-0 rounded-2xl bg-cream-200" aria-hidden />
      )}
      <div className="min-w-0">
        <p className="font-semibold">{event.title}</p>
        <p className="text-sm text-warm-600">{formatRange(event.start_at, event.end_at)}</p>
        {event.place && <p className="text-sm text-warm-600">{event.place.label}</p>}
        <div className="mt-1 flex items-center gap-2">
          <Badge>{EVENT_TYPE_LABEL[event.event_type] ?? event.event_type}</Badge>
          <span className="text-sm text-warm-500">사진 {event.photo_count}장</span>
        </div>
        {event.summary && <p className="mt-1 line-clamp-2 text-sm text-warm-700">{event.summary}</p>}
      </div>
    </Link>
  );
}
