import { Link, useOutletContext } from "react-router-dom";
import {
  ChevronRight,
  Feather,
  LayoutGrid,
  MessagesSquare,
  Settings,
  Sparkles,
  Upload,
  type LucideIcon,
} from "lucide-react";
import { useSpaceId } from "@/app/SpaceLayout";
import { displayName, josa } from "@/lib/format";
import type { SpaceRead } from "@/lib/types";

interface Item {
  to: string;
  label: string;
  hint: string;
  icon: LucideIcon;
  show: boolean;
}

/** 더보기 — 홈·기억 탭 밖의 메뉴 */
export function MorePage() {
  const sid = useSpaceId();
  const space = useOutletContext<SpaceRead>();
  const name = displayName(space);
  const editable = space.my_role !== "viewer" && space.status !== "archived";
  const items: Item[] = [
    { to: `/spaces/${sid}/chats`, label: "지난 대화", hint: "나눈 대화를 제목으로 찾아 다시 보기", icon: MessagesSquare, show: space.my_role !== "viewer" },
    { to: `/spaces/${sid}/upload`, label: "자료 올리기", hint: "대화 기록과 사진 추가", icon: Upload, show: editable },
    { to: `/spaces/${sid}/persona`, label: "말투 분석", hint: `${name}의 말투를 확인하고 고치기`, icon: Sparkles, show: true },
    { to: `/spaces/${sid}/farewell`, label: "작별 편지", hint: "하고 싶은 말을 편지로 남기기", icon: Feather, show: true },
    { to: "/spaces", label: "다른 공간", hint: "메모리 공간 목록", icon: LayoutGrid, show: true },
    { to: "/settings", label: "설정", hint: "이용 시간, 알림, 공간 관리", icon: Settings, show: true },
  ];
  return (
    <div>
      <h1 className="text-2xl font-semibold">더보기</h1>
      <p className="mb-5 mt-1 text-warm-600">{josa(name, "과/와")} 함께한 공간을 돌보는 메뉴예요.</p>
      <ul className="surface divide-y divide-cream-200 overflow-hidden">
        {items
          .filter((i) => i.show)
          .map(({ to, label, hint, icon: Icon }) => (
            <li key={to}>
              <Link to={to} className="flex items-center gap-4 px-5 py-4 text-warm-800 no-underline hover:bg-rose-50/60 hover:no-underline">
                <span className="flex h-10 w-10 items-center justify-center rounded-full bg-rose-50 text-rose-700">
                  <Icon className="h-5 w-5" aria-hidden />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{label}</span>
                  <span className="block text-sm text-warm-500">{hint}</span>
                </span>
                <ChevronRight className="h-5 w-5 text-warm-400" aria-hidden />
              </Link>
            </li>
          ))}
      </ul>
    </div>
  );
}
