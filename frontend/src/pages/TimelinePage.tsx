import { useMemo, useState } from "react";
import { Alert, EmptyState, Spinner } from "@/components/ui/feedback";
import { Input, Label } from "@/components/ui/input";
import { useSpaceId } from "@/app/SpaceLayout";
import { EventCard } from "@/features/memory/EventCard";
import { MemoryTabs } from "@/features/memory/MemoryTabs";
import { useMemories, type MemoryFilter } from "@/features/memory/api";
import { errorMessage } from "@/lib/api";
import type { MemoryEventRead } from "@/lib/types";

function groupByYearMonth(events: MemoryEventRead[]) {
  const years = new Map<number, Map<number, MemoryEventRead[]>>();
  for (const e of events) {
    const d = new Date(e.start_at);
    const y = d.getFullYear();
    const m = d.getMonth() + 1;
    if (!years.has(y)) years.set(y, new Map());
    const months = years.get(y)!;
    if (!months.has(m)) months.set(m, []);
    months.get(m)!.push(e);
  }
  return [...years.entries()].sort((a, b) => a[0] - b[0]);
}

export function TimelinePage() {
  const sid = useSpaceId();
  const [filter, setFilter] = useState<MemoryFilter>({});
  const { data, isLoading, error } = useMemories(sid, filter);
  const grouped = useMemo(() => groupByYearMonth(data ?? []), [data]);

  return (
    <div className="space-y-6">
      <div>
        <MemoryTabs spaceId={sid} />
        <h1 className="text-2xl font-semibold">추억 타임라인</h1>
      </div>
      <form className="surface grid gap-3 p-4 sm:grid-cols-3" onSubmit={(e) => e.preventDefault()}>
        <div>
          <Label htmlFor="from">언제부터</Label>
          <Input id="from" type="date" value={filter.from ?? ""} onChange={(e) => setFilter({ ...filter, from: e.target.value })} />
        </div>
        <div>
          <Label htmlFor="to">언제까지</Label>
          <Input id="to" type="date" value={filter.to ?? ""} onChange={(e) => setFilter({ ...filter, to: e.target.value })} />
        </div>
        <div>
          <Label htmlFor="place">장소</Label>
          <Input
            id="place"
            placeholder="예: 제주"
            value={filter.place ?? ""}
            onChange={(e) => setFilter({ ...filter, place: e.target.value })}
          />
        </div>
      </form>
      {isLoading && <Spinner />}
      {error && <Alert tone="warning">{errorMessage(error)}</Alert>}
      {data && data.length === 0 && (
        <EmptyState title="아직 정리된 추억이 없어요">사진을 올리면 날짜와 장소별로 추억을 묶어 드려요.</EmptyState>
      )}
      {grouped.map(([year, months]) => (
        <section key={year} aria-labelledby={`y${year}`}>
          <h2 id={`y${year}`} className="sticky top-0 z-10 bg-cream/90 py-2 text-xl font-semibold backdrop-blur">
            {year}년
          </h2>
          <div className="space-y-4 border-l-2 border-rose-100 pl-4">
            {[...months.entries()]
              .sort((a, b) => a[0] - b[0])
              .map(([month, events]) => (
                <div key={month}>
                  <h3 className="mb-2 text-warm-600">{month}월</h3>
                  <ul className="space-y-3">
                    {events.map((e) => (
                      <li key={e.id}>
                        <EventCard spaceId={sid} event={e} />
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
          </div>
        </section>
      ))}
    </div>
  );
}
