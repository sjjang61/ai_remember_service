import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight, FileText, Image as ImageIcon } from "lucide-react";
import { Dialog } from "@/components/ui/dialog";
import { Spinner } from "@/components/ui/feedback";
import { cn } from "@/lib/cn";
import { formatDate, formatTime, seasonLabel, yearMonthLabel } from "@/lib/format";
import type { TodayCardRead } from "@/lib/types";
import { useThread } from "./api";

function Thumb({ card }: { card: TodayCardRead }) {
  if (card.kind === "photo") {
    return card.thumb_url ? (
      <img src={card.thumb_url} alt="" className="h-24 w-28 shrink-0 rounded-2xl object-cover sm:w-32" />
    ) : (
      <div aria-hidden className="h-24 w-28 shrink-0 rounded-2xl bg-cream-200 sm:w-32" />
    );
  }
  // 대화 카드 — 편지지 느낌의 썸네일에 실제 문장을 손글씨체로
  return (
    <div
      aria-hidden
      className="flex h-24 w-28 shrink-0 items-center overflow-hidden rounded-2xl border border-cream-200 bg-[#F4E9D8] px-3 sm:w-32"
      style={{ backgroundImage: "repeating-linear-gradient(transparent 0 15px, rgba(160,130,100,.18) 15px 16px)" }}
    >
      <p className="line-clamp-3 -rotate-2 font-hand text-lg leading-4 text-warm-600">{card.title}</p>
    </div>
  );
}

function CardBody({ card }: { card: TodayCardRead }) {
  const Icon = card.kind === "photo" ? ImageIcon : FileText;
  const when = card.kind === "photo" ? seasonLabel(card.date) : yearMonthLabel(card.date);
  return (
    <>
      <Thumb card={card} />
      <div className="min-w-0 flex-1">
        <p className="line-clamp-2 text-[1.05rem] font-medium leading-snug text-warm-800">“{card.title}”</p>
        <p className="mt-1.5 flex items-center gap-1.5 text-sm text-warm-500">
          <Icon className="h-4 w-4" aria-hidden />
          {card.kind === "photo" ? "사진" : "대화"} · {when}
          {card.on_this_day && <span className="ml-1 rounded-full bg-rose-50 px-2 text-xs text-rose-700">이맘때</span>}
        </p>
      </div>
      <ChevronRight className="h-5 w-5 shrink-0 text-warm-400" aria-hidden />
    </>
  );
}

const rowClass =
  "surface flex w-full items-center gap-4 p-3 pr-4 text-left text-warm-800 no-underline transition-shadow hover:no-underline hover:shadow-float";

/** "오늘의 기억 카드" 목록. 사진 카드는 추억 상세로, 대화 카드는 그날의 대화를 연다. */
export function TodayCardList({ spaceId, cards, name }: { spaceId: number; cards: TodayCardRead[]; name: string }) {
  const [threadId, setThreadId] = useState<number | null>(null);
  return (
    <>
      <ul className="space-y-3">
        {cards.map((c) => (
          <li key={`${c.kind}-${c.event_id ?? c.thread_id}-${c.title}`}>
            {c.kind === "photo" && c.event_id ? (
              <Link to={`/spaces/${spaceId}/memories/${c.event_id}`} className={rowClass}>
                <CardBody card={c} />
              </Link>
            ) : (
              <button type="button" className={rowClass} onClick={() => setThreadId(c.thread_id)}>
                <CardBody card={c} />
              </button>
            )}
          </li>
        ))}
      </ul>
      <ThreadDialog spaceId={spaceId} threadId={threadId} name={name} onClose={() => setThreadId(null)} />
    </>
  );
}

/** 그날 나눈 실제 대화 (그분 · 나 메시지만) */
export function ThreadDialog({
  spaceId,
  threadId,
  name,
  onClose,
}: {
  spaceId: number;
  threadId: number | null;
  name: string;
  onClose: () => void;
}) {
  const { data, isLoading } = useThread(spaceId, threadId);
  return (
    <Dialog open={!!threadId} onClose={onClose} title={data ? `${formatDate(data.started_at)}의 대화` : "그날의 대화"}>
      {isLoading && <Spinner />}
      {data && (
        <ul className="max-h-[60vh] space-y-2 overflow-y-auto pr-1" aria-label="실제 대화 기록">
          {data.messages.map((m, i) => {
            const mine = m.speaker_role === "user";
            return (
              <li key={i} className={cn("flex flex-col", mine ? "items-end" : "items-start")}>
                {!mine && <span className="mb-0.5 text-xs text-warm-500">{name}</span>}
                <span
                  className={cn(
                    "max-w-[85%] whitespace-pre-wrap rounded-2xl px-3.5 py-2",
                    mine ? "rounded-br-md bg-sage-600 text-white" : "rounded-bl-md bg-cream-100 text-warm-800",
                  )}
                >
                  {m.content}
                </span>
                <span className="mt-0.5 text-xs text-warm-500">{formatTime(m.sent_at)}</span>
              </li>
            );
          })}
        </ul>
      )}
      <p className="mt-4 text-sm text-warm-500">실제로 주고받은 기록이에요. 다른 분들의 메시지는 보관하지 않아요.</p>
    </Dialog>
  );
}
