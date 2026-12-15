import { Link } from "react-router-dom";
import { ChevronRight, MessageCircle } from "lucide-react";
import { formatDate, formatTime } from "@/lib/format";
import type { ChatSessionRead } from "@/lib/types";

export const MODE_LABEL: Record<string, string> = { free: "자유 대화", recall: "추억 회상", farewell: "작별 인사" };

/** 메시지가 없는 빈 대화는 목록에서 숨긴다 (CLAUDE.md 12) */
export const visibleSessions = (sessions: ChatSessionRead[] | undefined) =>
  (sessions ?? []).filter((s) => (s.turn_count ?? 0) > 0);

function when(iso: string): string {
  const d = new Date(iso);
  const today = new Date();
  const days = Math.round(
    (new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime() -
      new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()) /
      86_400_000,
  );
  if (days === 0) return `오늘 ${formatTime(iso)}`;
  if (days === 1) return "어제";
  if (days < 7) return `${days}일 전`;
  return formatDate(iso, d.getFullYear() === today.getFullYear() ? { year: undefined } : {});
}

/** 지난 대화 목록 — 요약 제목 · 언제 · 종류 */
export function ChatSessionList({ spaceId, sessions }: { spaceId: number; sessions: ChatSessionRead[] }) {
  return (
    <ul className="surface divide-y divide-cream-200 overflow-hidden" aria-label="지난 대화 목록">
      {sessions.map((s) => {
        const at = s.last_activity_at ?? s.started_at;
        return (
          <li key={s.id}>
            <Link
              to={`/spaces/${spaceId}/chat/${s.id}`}
              className="flex items-center gap-3 px-4 py-3.5 text-warm-800 no-underline hover:bg-rose-50/60 hover:no-underline"
            >
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-sage-50 text-sage-700">
                <MessageCircle className="h-5 w-5" aria-hidden />
              </span>
              <span className="min-w-0 flex-1">
                <span className={s.title ? "block truncate font-medium" : "block truncate text-warm-600"}>
                  {s.title ?? `${formatDate(s.started_at, { year: undefined })}의 대화`}
                </span>
                <span className="block text-sm text-warm-500">
                  {when(at)}
                  {s.mode !== "free" && ` · ${MODE_LABEL[s.mode] ?? s.mode}`}
                </span>
              </span>
              <ChevronRight className="h-5 w-5 shrink-0 text-warm-400" aria-hidden />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
