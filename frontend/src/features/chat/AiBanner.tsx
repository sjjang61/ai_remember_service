import { Info } from "lucide-react";
import { aiNotice } from "@/lib/format";

/** AI 고지 배너 — 채팅 화면 상단에 상시 노출 (CLAUDE.md 2.1). 닫기 버튼 없음. */
export function AiBanner({ name, notice }: { name: string; notice?: string }) {
  return (
    <div
      role="note"
      aria-label="AI 고지"
      className="sticky top-0 z-10 flex items-start justify-center gap-2 rounded-2xl bg-cream-100/95 px-4 py-2.5 text-center text-sm text-warm-700 backdrop-blur"
    >
      <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <span>
        {notice || aiNotice(name)}
        <span className="block font-medium text-warm-800">언제든 멈출 수 있어요</span>
      </span>
    </div>
  );
}
