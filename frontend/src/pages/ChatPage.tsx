import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useOutletContext, useParams } from "react-router-dom";
import { ChevronLeft, MoreHorizontal } from "lucide-react";
import { LeafSprig } from "@/components/decor/Floral";
import { HelpTrigger } from "@/features/safety/HelpButton";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Alert, Spinner } from "@/components/ui/feedback";
import { useSpaceId } from "@/app/SpaceLayout";
import { ChatView } from "@/features/chat/ChatView";
import { UsageBar } from "@/features/chat/UsageBar";
import { useChatSessions, useChatTurns, useEndChat, useStartChat } from "@/features/chat/api";
import { downloadText } from "@/features/space/api";
import { errorMessage } from "@/lib/api";
import { ChatSessionList, MODE_LABEL, visibleSessions } from "@/features/chat/ChatSessionList";
import { displayName, josa } from "@/lib/format";
import type { ChatMode, SpaceRead } from "@/lib/types";


export function ChatStartPage() {
  const sid = useSpaceId();
  const space = useOutletContext<SpaceRead>();
  const start = useStartChat(sid);
  const { data: sessions } = useChatSessions(sid);
  const nav = useNavigate();
  const name = displayName(space);

  async function begin(mode: ChatMode) {
    const s = await start.mutateAsync({ mode });
    nav(`/spaces/${sid}/chat/${s.id}`);
  }

  if (space.status === "archived") return <Alert tone="info">추모 보관된 공간이라 새 대화를 시작할 수 없어요.</Alert>;

  return (
    <div className="space-y-6">
      <Alert tone="info">
        이 대화는 {name}님의 기록을 바탕으로 AI가 재구성한 것입니다. 실제 {name}님이 아니며, 기록에 없는 이야기는 지어내지
        않도록 만들어졌어요.
      </Alert>
      <div className="grid gap-4 sm:grid-cols-2">
        <Card>
          <CardTitle>편하게 이야기하기</CardTitle>
          <CardDescription>요즘 이야기, 하고 싶었던 말을 자유롭게 건네 보세요.</CardDescription>
          <Button className="mt-4" onClick={() => begin("free")} disabled={start.isPending}>
            대화 시작
          </Button>
        </Card>
        <Card>
          <CardTitle>작별 인사 나누기</CardTitle>
          <CardDescription>마지막으로 전하고 싶은 말을 정리해 보는 대화예요.</CardDescription>
          <Button variant="outline" className="mt-4" onClick={() => begin("farewell")} disabled={start.isPending}>
            작별 대화 시작
          </Button>
        </Card>
      </div>
      <p className="text-warm-600">
        특정 추억에 대해 이야기하고 싶다면 <Link to={`/spaces/${sid}/memories`}>추억 타임라인</Link>에서 "이 날 이야기하기"를
        눌러 주세요.
      </p>
      {start.error && <Alert tone="warning">{errorMessage(start.error)}</Alert>}
      {visibleSessions(sessions).length > 0 && (
        <section aria-labelledby="past">
          <div className="mb-2 flex items-center justify-between">
            <h2 id="past" className="text-lg font-semibold">
              지난 대화
            </h2>
            <Link to={`/spaces/${sid}/chats`} className="text-sm text-warm-500 no-underline hover:text-warm-700">
              모두 보기
            </Link>
          </div>
          <ChatSessionList spaceId={sid} sessions={visibleSessions(sessions).slice(0, 5)} />
        </section>
      )}
    </div>
  );
}

/** 대화 화면 상단 ··· 메뉴 (내보내기 · 마치기) — 도움 받기는 옆의 HelpTrigger */
function ChatMenu({ onExport, onEnd, ended }: { onExport: () => void; onEnd: () => void; ended: boolean }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);
  const item = "block w-full px-4 py-2.5 text-left hover:bg-cream-100";
  const run = (fn: () => void) => () => {
    setOpen(false);
    fn();
  };
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        aria-label="대화 메뉴"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="rounded-full p-2 text-warm-700 hover:bg-cream-100"
      >
        <MoreHorizontal className="h-6 w-6" aria-hidden />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 top-11 z-30 w-44 overflow-hidden rounded-2xl border border-white/70 bg-cream-50 py-1 shadow-float">
          <button role="menuitem" className={item} onClick={run(onExport)}>
            대화 내보내기
          </button>
          {!ended && (
            <button role="menuitem" className={item} onClick={run(onEnd)}>
              대화 마치기
            </button>
          )}
        </div>
      )}
    </div>
  );
}

export function ChatPage() {
  const sid = useSpaceId();
  const space = useOutletContext<SpaceRead>();
  const sessionId = Number(useParams().sessionId);
  const { data: turns, isLoading, error } = useChatTurns(sessionId);
  const { data: sessions } = useChatSessions(sid);
  const end = useEndChat(sessionId);
  const nav = useNavigate();
  const session = sessions?.find((s) => s.id === sessionId);
  const name = displayName(space);

  return (
    <div className="relative -mt-4 flex h-[calc(100dvh-5.25rem)] min-h-[30rem] flex-col">
      <LeafSprig className="absolute -right-2 -top-1 h-16 w-24 opacity-70" />
      <header className="relative flex items-center justify-between gap-2 pb-3">
        <Link to={`/spaces/${sid}`} aria-label="공간 홈으로" className="rounded-full p-2 text-warm-700 hover:bg-cream-100">
          <ChevronLeft className="h-6 w-6" aria-hidden />
        </Link>
        <div className="min-w-0 text-center">
          <h1 className="truncate text-xl font-semibold">{josa(name, "과/와")}의 대화</h1>
          {session?.title ? (
            <p className="truncate text-sm text-warm-500">{session.title}</p>
          ) : (
            session && session.mode !== "free" && <p className="text-sm text-warm-500">{MODE_LABEL[session.mode]}</p>
          )}
        </div>
        <div className="flex items-center gap-1">
        <HelpTrigger />
        <ChatMenu
          ended={!!session?.ended_at}
          onExport={() => downloadText(`/chat/sessions/${sessionId}/export`, `dasi-uri-chat-${sessionId}.txt`)}
          onEnd={async () => {
            await end.mutateAsync();
            nav(`/spaces/${sid}/chat/new`);
          }}
        />
        </div>
      </header>
      {isLoading && <Spinner />}
      {error && <Alert tone="warning">{errorMessage(error)}</Alert>}
      {turns && (
        <ChatView
          spaceId={sid}
          sessionId={sessionId}
          name={name}
          avatarUrl={space.profile_image_url}
          aiNoticeText={session?.ai_notice}
          initialTurns={turns}
          readOnly={space.status === "archived" || space.my_role === "viewer" || !!session?.ended_at}
          usageSlot={<UsageBar />}
        />
      )}
    </div>
  );
}
