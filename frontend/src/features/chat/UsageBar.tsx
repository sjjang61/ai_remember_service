import { useUsage } from "@/features/settings/api";
import { cn } from "@/lib/cn";

/** 오늘 이용 시간 / 한도 (CLAUDE.md 2.5) */
export function UsageBar() {
  const { data } = useUsage();
  if (!data) return null;
  const mins = Math.round(data.chat_minutes);
  return (
    <div
      className={cn(
        "mt-2 rounded-2xl px-4 py-1.5 text-center text-sm",
        data.over_limit ? "bg-rose-50 text-rose-700" : "text-warm-500",
      )}
      aria-label="오늘 이용 시간"
    >
      오늘 {mins}분 / {data.daily_limit_minutes}분
      {data.over_limit && " · 오늘은 충분히 이야기 나누셨어요. 잠시 쉬어 가는 건 어떨까요?"}
      {data.suggest_counseling && (
        <span className="block">요즘 자주 찾아와 주셨네요. 전문 애도 상담도 도움이 될 수 있어요 (1577-0199).</span>
      )}
    </div>
  );
}
