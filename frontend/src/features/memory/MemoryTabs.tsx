import { Link } from "react-router-dom";
import { cn } from "@/lib/cn";
import { useSpaceSection } from "@/app/SpaceLayout";

const TABS = [
  { to: "memories", label: "타임라인" },
  { to: "map", label: "지도" },
  { to: "photos", label: "사진" },
] as const;

/** 기억 탭 안의 보기 전환 (타임라인 · 지도 · 사진) */
export function MemoryTabs({ spaceId }: { spaceId: number }) {
  const section = useSpaceSection();
  return (
    <nav aria-label="기억 보기 방식" className="mb-5 flex rounded-full bg-cream-100 p-1">
      {TABS.map((t) => {
        const active = section === t.to;
        return (
          <Link
            key={t.to}
            to={`/spaces/${spaceId}/${t.to}`}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex-1 rounded-full py-2 text-center no-underline hover:no-underline",
              active ? "bg-cream-50 font-semibold text-rose-700 shadow-soft" : "text-warm-600 hover:text-warm-800",
            )}
          >
            {t.label}
          </Link>
        );
      })}
    </nav>
  );
}
