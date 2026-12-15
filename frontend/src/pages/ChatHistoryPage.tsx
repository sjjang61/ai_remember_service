import { Link, useOutletContext } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { useSpaceId } from "@/app/SpaceLayout";
import { EmptyState, Spinner } from "@/components/ui/feedback";
import { ChatSessionList, visibleSessions } from "@/features/chat/ChatSessionList";
import { useChatSessions } from "@/features/chat/api";
import { displayName, josa } from "@/lib/format";
import type { SpaceRead } from "@/lib/types";

/** 지난 대화 — 요약 제목으로 알아볼 수 있는 내 대화 목록 (CLAUDE.md 12) */
export function ChatHistoryPage() {
  const sid = useSpaceId();
  const space = useOutletContext<SpaceRead>();
  const name = displayName(space);
  const { data, isLoading } = useChatSessions(sid);
  const sessions = visibleSessions(data);
  const canChat = space.my_role !== "viewer" && space.status !== "archived";

  return (
    <div>
      <div className="mb-5 flex items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">지난 대화</h1>
          <p className="mt-1 text-warm-600">{josa(name, "과/와")} 나눈 이야기를 다시 펼쳐 볼 수 있어요.</p>
        </div>
        {canChat && (
          <Link
            to={`/spaces/${sid}/chat/new`}
            className="flex shrink-0 items-center gap-1.5 rounded-full bg-rose-600 px-4 py-2 text-white no-underline hover:bg-rose-700 hover:no-underline"
          >
            <Sparkles className="h-4 w-4" aria-hidden />새 대화
          </Link>
        )}
      </div>
      {isLoading && <Spinner />}
      {!isLoading && sessions.length === 0 && (
        <EmptyState title="아직 나눈 대화가 없어요">대화를 시작하면 이곳에 제목과 함께 차곡차곡 남아요.</EmptyState>
      )}
      {sessions.length > 0 && <ChatSessionList spaceId={sid} sessions={sessions} />}
    </div>
  );
}
