import { Link, useNavigate, useOutletContext } from "react-router-dom";
import { CalendarDays, ChevronRight, Clock, Heart, Images, Settings, Sparkles } from "lucide-react";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Alert, EmptyState } from "@/components/ui/feedback";
import { CarnationSprig } from "@/components/decor/Floral";
import { useSpaceId } from "@/app/SpaceLayout";
import { useChatSessions, useStartChat } from "@/features/chat/api";
import { ChatSessionList, visibleSessions } from "@/features/chat/ChatSessionList";
import { useTodayCards } from "@/features/memory/api";
import { TodayCardList } from "@/features/memory/TodayCards";
import { errorMessage } from "@/lib/api";
import { displayName, josa, nextAnniversary } from "@/lib/format";
import type { SpaceRead } from "@/lib/types";

function heroLine(name: string, days: number | null): string {
  if (days === 0) return `오늘은 ${name}의 기일이에요.\n함께 기억해요`;
  if (days !== null && days <= 7) return `${days}일 뒤면 ${name}의 기일이에요`;
  return `오늘도 ${josa(name, "을/를")}\n기억하는 날이에요`;
}

function Hero({ space }: { space: SpaceRead }) {
  const name = displayName(space);
  const anniv = nextAnniversary(space.death_date);
  return (
    <section
      aria-label={`${name} 소개`}
      className="surface relative overflow-hidden bg-gradient-to-br from-cream-50 via-cream-50 to-rose-50 p-5 sm:p-6"
    >
      <CarnationSprig className="absolute -bottom-3 right-1 h-28 w-24 opacity-80 sm:h-36 sm:w-28" />
      <div className="relative flex items-center gap-5">
        <Avatar src={space.profile_image_url} name={name} className="h-28 w-28 text-4xl shadow-soft sm:h-36 sm:w-36" />
        <div className="min-w-0 pr-10">
          <h2 className="flex items-center gap-1.5 text-xl font-semibold text-warm-800 sm:text-2xl">
            사랑하는 {name}
            <Heart className="h-5 w-5 fill-rose-300 text-rose-300" aria-hidden />
          </h2>
          {anniv && (
            <p className="mt-2 flex items-center gap-1.5 text-warm-600">
              <CalendarDays className="h-4 w-4" aria-hidden />
              기일 <span className="font-medium text-warm-700">{anniv.label}</span>
            </p>
          )}
          <p className="mt-3 whitespace-pre-line font-hand text-2xl leading-7 text-warm-600">
            “{heroLine(name, anniv ? anniv.daysLeft : null)}”
          </p>
          {space.status === "archived" && (
            <p className="mt-2 inline-block rounded-full bg-cream-100 px-3 py-0.5 text-sm text-warm-600">추모 보관된 공간</p>
          )}
        </div>
      </div>
    </section>
  );
}

export function SpaceHomePage() {
  const sid = useSpaceId();
  const space = useOutletContext<SpaceRead>();
  const name = displayName(space);
  const { data: cards, isLoading } = useTodayCards(sid);
  const start = useStartChat(sid);
  const { data: sessions } = useChatSessions(sid);
  const recent = visibleSessions(sessions).slice(0, 3);
  const nav = useNavigate();
  const canChat = space.my_role !== "viewer" && space.status !== "archived";
  const canUpload = space.my_role !== "viewer" && space.status !== "archived";

  async function beginChat() {
    const s = await start.mutateAsync({ mode: "free" });
    nav(`/spaces/${sid}/chat/${s.id}`);
  }

  return (
    <div className="space-y-7">
      <header className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-warm-800">기억의 온도</h1>
          <p className="mt-1 text-warm-600">언제나, 그분을 기억해요</p>
        </div>
        <Link to="/settings" aria-label="설정" className="rounded-full p-2 text-warm-700 hover:bg-cream-100">
          <Settings className="h-7 w-7" aria-hidden />
        </Link>
      </header>

      <Hero space={space} />

      <section aria-labelledby="today-cards">
        <div className="mb-3 flex items-center justify-between">
          <h2 id="today-cards" className="text-lg font-semibold">
            오늘의 기억 카드
          </h2>
          <Link to={`/spaces/${sid}/memories`} className="flex items-center text-sm text-warm-500 no-underline hover:text-warm-700">
            더보기 <ChevronRight className="h-4 w-4" aria-hidden />
          </Link>
        </div>
        {isLoading && (
          <ul className="space-y-3" aria-label="기억 카드 불러오는 중">
            {[0, 1, 2].map((i) => (
              <li key={i} className="surface h-[7.5rem] animate-pulse" />
            ))}
          </ul>
        )}
        {cards && cards.length > 0 && <TodayCardList spaceId={sid} cards={cards} name={name} />}
        {cards && cards.length === 0 && (
          <EmptyState title="아직 기억 카드가 없어요">
            함께 나눈 대화와 사진을 올리면, 날마다 {josa(name, "과/와")}의 기억을 꺼내 드릴게요.
            {canUpload && (
              <div className="mt-3">
                <Link to={`/spaces/${sid}/upload`}>자료 올리러 가기</Link>
              </div>
            )}
          </EmptyState>
        )}
      </section>

      <div className="space-y-3">
        {canChat && (
          <Button size="lg" className="w-full text-lg" onClick={beginChat} disabled={start.isPending}>
            <Sparkles className="h-5 w-5" aria-hidden />
            대화 시작
            <ChevronRight className="h-5 w-5" aria-hidden />
          </Button>
        )}
        {start.error && <Alert tone="warning">{errorMessage(start.error)}</Alert>}
        <div className="grid grid-cols-2 gap-3">
          <Link
            to={`/spaces/${sid}/photos`}
            className="flex h-12 items-center justify-center gap-2 rounded-full border border-rose-200 bg-cream-50/80 text-warm-800 no-underline hover:bg-rose-50 hover:no-underline"
          >
            <Images className="h-5 w-5" aria-hidden />
            사진에서 기억 찾기
          </Link>
          <Link
            to={`/spaces/${sid}/memories`}
            className="flex h-12 items-center justify-center gap-2 rounded-full border border-rose-200 bg-cream-50/80 text-warm-800 no-underline hover:bg-rose-50 hover:no-underline"
          >
            <Clock className="h-5 w-5" aria-hidden />
            타임라인 보기
          </Link>
        </div>
      </div>

      {recent.length > 0 && (
        <section aria-labelledby="recent-chats">
          <div className="mb-3 flex items-center justify-between">
            <h2 id="recent-chats" className="text-lg font-semibold">
              지난 대화
            </h2>
            <Link to={`/spaces/${sid}/chats`} className="flex items-center text-sm text-warm-500 no-underline hover:text-warm-700">
              모두 보기 <ChevronRight className="h-4 w-4" aria-hidden />
            </Link>
          </div>
          <ChatSessionList spaceId={sid} sessions={recent} />
        </section>
      )}
    </div>
  );
}
