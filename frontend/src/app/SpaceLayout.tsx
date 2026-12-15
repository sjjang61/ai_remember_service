import { Link, Outlet, useLocation, useParams } from "react-router-dom";
import { Heart, House, UserRound, type LucideIcon } from "lucide-react";
import { useSpace } from "@/features/space/api";
import { Avatar } from "@/components/ui/avatar";
import { Alert, Spinner } from "@/components/ui/feedback";
import { errorMessage } from "@/lib/api";
import { displayName } from "@/lib/format";
import { cn } from "@/lib/cn";

export function useSpaceId(): number {
  const { id } = useParams();
  return Number(id);
}

/** /spaces/:id 뒤의 경로 — "" 는 홈 */
export function useSpaceSection(): string {
  const { pathname } = useLocation();
  return pathname.replace(/^\/spaces\/\d+\/?/, "");
}

const MEMORY_SECTIONS = /^(memories|map|photos)(\/|$)/;
/** 홈에서 들어가는 화면 (지난 대화) — 홈 탭이 켜진다 */
const HOME_SECTIONS = /^(|chats\/?)$/;
export const isChatSessionSection = (section: string) => /^chat\/\d+/.test(section);

function TabLink({ to, label, icon: Icon, active }: { to: string; label: string; icon: LucideIcon; active: boolean }) {
  return (
    <Link
      to={to}
      aria-current={active ? "page" : undefined}
      className={cn(
        "relative flex flex-1 flex-col items-center gap-0.5 py-2 text-sm no-underline hover:no-underline",
        active ? "font-semibold text-rose-700" : "text-warm-500 hover:text-warm-700",
      )}
    >
      <Icon className={cn("h-6 w-6", active && "fill-rose-100")} aria-hidden />
      {label}
      {active && <span aria-hidden className="absolute -bottom-0.5 h-0.5 w-16 rounded-full bg-rose-500" />}
    </Link>
  );
}

/** 하단 탭 (홈 · 기억 · 더보기) — CLAUDE.md 12 */
function BottomTabs({ spaceId, section }: { spaceId: number; section: string }) {
  const base = `/spaces/${spaceId}`;
  return (
    <nav
      aria-label="공간 메뉴"
      className="fixed inset-x-0 bottom-0 z-40 border-t border-white/70 bg-cream-50/95 pb-[env(safe-area-inset-bottom)] shadow-[0_-6px_24px_-12px_rgba(120,90,70,0.25)] backdrop-blur"
    >
      <div className="mx-auto flex max-w-xl px-6">
        <TabLink to={base} label="홈" icon={House} active={HOME_SECTIONS.test(section)} />
        <TabLink to={`${base}/memories`} label="기억" icon={Heart} active={MEMORY_SECTIONS.test(section)} />
        <TabLink
          to={`${base}/more`}
          label="더보기"
          icon={UserRound}
          active={!HOME_SECTIONS.test(section) && !MEMORY_SECTIONS.test(section)}
        />
      </div>
    </nav>
  );
}

export function SpaceLayout() {
  const id = useSpaceId();
  const section = useSpaceSection();
  const { data: space, isLoading, error } = useSpace(id);
  if (isLoading) return <Spinner />;
  if (error || !space) return <Alert tone="warning">{errorMessage(error) || "공간을 찾을 수 없어요."}</Alert>;
  const name = displayName(space);
  const inChat = isChatSessionSection(section);
  const isHome = section === "";

  return (
    <div className={cn("mx-auto max-w-xl", !inChat && "pb-24")}>
      {!isHome && !inChat && (
        <Link
          to={`/spaces/${id}`}
          className="mb-5 inline-flex items-center gap-2.5 rounded-full py-1 pr-3 text-warm-700 no-underline hover:no-underline"
          aria-label={`${name} 공간 홈으로`}
        >
          <Avatar src={space.profile_image_url} name={name} className="h-9 w-9 text-sm" />
          <span className="font-semibold">{name}</span>
          {space.status === "archived" && <span className="text-sm text-warm-500">· 추모 보관됨</span>}
        </Link>
      )}
      <Outlet context={space} />
      {!inChat && <BottomTabs spaceId={id} section={section} />}
    </div>
  );
}
