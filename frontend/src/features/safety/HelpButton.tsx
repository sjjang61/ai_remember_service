import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useUIStore } from "@/lib/authStore";
import type { SafetyResources } from "@/lib/types";
import { Dialog } from "@/components/ui/dialog";
import { LifeBuoy } from "lucide-react";
import { cn } from "@/lib/cn";
import { CrisisCard, DEFAULT_CRISIS_MESSAGE, DEFAULT_RESOURCES } from "./CrisisCard";

/**
 * 떠 있는 버튼 위치 — raised: 하단 탭 위로 올림, inline: 화면이 자체 버튼(HelpTrigger)을 두므로 숨김.
 * inline 화면에서도 다이얼로그는 여기서 그린다.
 */
export type HelpPlacement = "default" | "raised" | "inline";

/** 화면 안에 두는 "도움 받기" 버튼 (예: 대화 화면 상단) */
export function HelpTrigger({ className }: { className?: string }) {
  const setOpen = useUIStore((s) => s.setHelpOpen);
  return (
    <button
      type="button"
      onClick={() => setOpen(true)}
      className={cn(
        "inline-flex items-center gap-1 rounded-full border border-care-600/30 bg-care-50 px-3 py-1.5 text-sm font-semibold text-care-700 hover:bg-care-600 hover:text-white",
        className,
      )}
    >
      <LifeBuoy className="h-4 w-4" aria-hidden />
      도움 받기
    </button>
  );
}

/** 어떤 화면에서도 즉시 접근 가능한 "도움 받기" 버튼 (CLAUDE.md 12). 서버 장애 시에도 기본 연락처를 보여준다. */
export function HelpButton({ placement = "default" }: { placement?: HelpPlacement }) {
  const open = useUIStore((s) => s.helpOpen);
  const setOpen = useUIStore((s) => s.setHelpOpen);
  const { data } = useQuery({
    queryKey: ["safety", "resources"],
    queryFn: () => api<SafetyResources>("/safety/resources"),
    enabled: open,
    staleTime: Infinity,
    retry: false,
  });
  return (
    <>
      {placement !== "inline" && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className={cn(
            "fixed right-5 z-[1000] rounded-full bg-care-600 px-5 py-3 font-semibold text-white shadow-lg hover:bg-care-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-care-700",
            placement === "raised" ? "bottom-24" : "bottom-5",
          )}
        >
          도움 받기
        </button>
      )}
      <Dialog open={open} onClose={() => setOpen(false)} title="도움 받기">
        <CrisisCard
          message={data?.message ?? DEFAULT_CRISIS_MESSAGE}
          resources={data?.resources ?? DEFAULT_RESOURCES}
        />
        <p className="mt-4 text-sm text-warm-600">
          이 서비스는 의학적·심리치료적 진단을 제공하지 않습니다. 오래 힘드시다면 가까운 정신건강복지센터의 애도 상담을
          권해드려요.
        </p>
      </Dialog>
    </>
  );
}
