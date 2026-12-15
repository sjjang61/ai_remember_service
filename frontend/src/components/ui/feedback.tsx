import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

export function Badge({ className, ...props }: HTMLAttributes<HTMLSpanElement>) {
  return (
    <span
      className={cn("inline-flex items-center rounded-full bg-sage-50 px-2.5 py-0.5 text-sm text-sage-700", className)}
      {...props}
    />
  );
}

export function Alert({
  tone = "info",
  title,
  children,
  className,
}: {
  tone?: "info" | "warning" | "danger";
  title?: string;
  children?: ReactNode;
  className?: string;
}) {
  const tones = {
    info: "border-sage-100 bg-sage-50 text-sage-700",
    warning: "border-cream-300 bg-cream-100 text-warm-700",
    danger: "border-care-600/30 bg-care-50 text-care-700",
  };
  return (
    <div role={tone === "danger" ? "alert" : "status"} className={cn("rounded-2xl border p-4", tones[tone], className)}>
      {title && <p className="font-semibold">{title}</p>}
      {children && <div className={title ? "mt-1" : ""}>{children}</div>}
    </div>
  );
}

export function Progress({ value, label }: { value: number; label: string }) {
  const v = Math.max(0, Math.min(100, value));
  return (
    <div role="progressbar" aria-label={label} aria-valuenow={v} aria-valuemin={0} aria-valuemax={100}>
      <div className="h-2 w-full overflow-hidden rounded-full bg-cream-200">
        <div className="h-full rounded-full bg-rose-400 transition-[width]" style={{ width: `${v}%` }} />
      </div>
    </div>
  );
}

export function Spinner({ label = "불러오는 중" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 py-6 text-warm-500">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-warm-300 border-t-rose-500" aria-hidden />
      <span>{label}</span>
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-3xl border border-dashed border-cream-300 bg-cream-50/60 p-8 text-center">
      <p className="font-medium text-warm-700">{title}</p>
      {children && <div className="mt-3 text-warm-600">{children}</div>}
    </div>
  );
}
