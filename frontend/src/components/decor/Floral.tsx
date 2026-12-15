import { cn } from "@/lib/cn";

/** 은은한 카네이션 가지 장식 (보조 그래픽, 스크린리더에서 숨김). */
export function CarnationSprig({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 120 140" aria-hidden focusable="false" className={cn("pointer-events-none select-none", className)}>
      <path d="M62 138 C60 110 58 88 52 64" stroke="#8C9C84" strokeWidth="2.2" fill="none" strokeLinecap="round" />
      <path d="M57 104 C40 98 30 86 26 72 C40 76 52 88 57 104Z" fill="#AAB8A2" opacity="0.85" />
      <path d="M60 120 C76 114 88 102 92 88 C78 92 66 104 60 120Z" fill="#C5D0BE" opacity="0.9" />
      <g transform="translate(50 46)">
        {[0, 40, 80, 120, 160, 200, 240, 280, 320].map((r) => (
          <path
            key={r}
            transform={`rotate(${r})`}
            d="M0 0 C-7 -8 -6 -20 0 -24 C6 -20 7 -8 0 0Z"
            fill={r % 80 === 0 ? "#E9C8C1" : "#D9A9A1"}
            opacity="0.9"
          />
        ))}
        <circle r="5" fill="#C98E87" />
      </g>
    </svg>
  );
}

/** 작은 잎 가지 */
export function LeafSprig({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 120 80" aria-hidden focusable="false" className={cn("pointer-events-none select-none", className)}>
      <path d="M4 70 C40 60 80 40 116 8" stroke="#8C9C84" strokeWidth="2" fill="none" strokeLinecap="round" />
      {[
        [24, 62, -30],
        [44, 54, -40],
        [64, 42, -50],
        [84, 30, -55],
        [100, 18, -60],
      ].map(([x, y, r], i) => (
        <ellipse key={i} cx={x} cy={y - 8} rx="6" ry="12" transform={`rotate(${r} ${x} ${y})`} fill={i % 2 ? "#C5D0BE" : "#AAB8A2"} />
      ))}
      <circle cx="108" cy="14" r="7" fill="#F4E1DC" />
      <circle cx="108" cy="14" r="3" fill="#E9C8C1" />
    </svg>
  );
}
