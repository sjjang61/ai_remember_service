import { useEffect, useRef, type ReactNode } from "react";

/** 네이티브 <dialog> 기반 모달 — 포커스 트랩/ESC 닫기를 브라우저가 처리. */
export function Dialog({
  open,
  onClose,
  title,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) {
      if (typeof el.showModal === "function") el.showModal();
      else el.setAttribute("open", "");
    } else if (!open && el.open) {
      if (typeof el.close === "function") el.close();
      else el.removeAttribute("open");
    }
  }, [open]);
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-labelledby="dialog-title"
      className="w-[min(92vw,32rem)] rounded-3xl border border-white/70 bg-cream-50 p-0 text-warm-800 shadow-float backdrop:bg-warm-800/40"
    >
      {open && (
        <div className="p-6">
          <div className="flex items-start justify-between gap-4">
            <h2 id="dialog-title" className="text-lg font-semibold">
              {title}
            </h2>
            <button onClick={onClose} className="rounded-full p-1.5 text-warm-500 hover:bg-cream-100" aria-label="닫기">
              ✕
            </button>
          </div>
          <div className="mt-4">{children}</div>
        </div>
      )}
    </dialog>
  );
}
