import { cn } from "@/lib/cn";

/** 프로필 사진 (없으면 이름 첫 글자). 장식용이므로 alt 는 비운다 — 이름은 주변 텍스트로 전달. */
export function Avatar({ src, name, className }: { src: string | null | undefined; name: string; className?: string }) {
  return src ? (
    <img src={src} alt="" className={cn("shrink-0 rounded-full object-cover ring-2 ring-white", className)} />
  ) : (
    <div
      aria-hidden
      className={cn(
        "flex shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-rose-100 to-cream-200 font-semibold text-rose-700 ring-2 ring-white",
        className,
      )}
    >
      {name.slice(0, 1)}
    </div>
  );
}
