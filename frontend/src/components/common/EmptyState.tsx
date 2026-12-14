import type { ReactNode } from "react";

interface EmptyStateProps {
  icon: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
  tone?: "neutral" | "warning" | "error";
}

const TONE_CLASSES: Record<NonNullable<EmptyStateProps["tone"]>, string> = {
  neutral: "border-[#E2E8F0] bg-white",
  warning: "border-amber-200 bg-amber-50/50",
  error: "border-red-200 bg-red-50/50",
};

const ICON_CLASSES: Record<NonNullable<EmptyStateProps["tone"]>, string> = {
  neutral: "bg-slate-100 text-[#64748B]",
  warning: "bg-amber-100 text-amber-700",
  error: "bg-red-100 text-red-700",
};

export function EmptyState({
  icon,
  title,
  description,
  action,
  tone = "neutral",
}: EmptyStateProps) {
  return (
    <div
      className={`flex flex-col items-center justify-center rounded-xl border p-8 text-center ${TONE_CLASSES[tone]}`}
    >
      <div
        className={`flex h-10 w-10 items-center justify-center rounded-lg ${ICON_CLASSES[tone]}`}
        aria-hidden="true"
      >
        {icon}
      </div>
      <h3 className="mt-3 text-sm font-semibold text-[#10243A]">{title}</h3>
      <p className="mt-1.5 max-w-md text-xs leading-relaxed text-[#64748B]">
        {description}
      </p>
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}
