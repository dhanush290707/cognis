import type { ReactNode } from "react";

interface KpiCardProps {
  title: string;
  value: string;
  subtitle: string;
  icon: ReactNode;
  accent?: "neutral" | "emerald" | "amber" | "red" | "cyan";
}

const ACCENT_ICON: Record<NonNullable<KpiCardProps["accent"]>, string> = {
  neutral: "bg-slate-100 text-[#64748B]",
  emerald: "bg-emerald-50 text-emerald-600",
  amber: "bg-amber-50 text-amber-600",
  red: "bg-red-50 text-red-600",
  cyan: "bg-teal-50 text-[#0D9488]",
};

const ACCENT_VALUE: Record<NonNullable<KpiCardProps["accent"]>, string> = {
  neutral: "text-[#10243A]",
  emerald: "text-emerald-700",
  amber: "text-amber-700",
  red: "text-red-700",
  cyan: "text-[#10243A]",
};

export function KpiCard({
  title,
  value,
  subtitle,
  icon,
  accent = "neutral",
}: KpiCardProps) {
  return (
    <article className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-medium text-[#64748B]">{title}</p>
        <span
          className={`flex h-8 w-8 items-center justify-center rounded-lg ${ACCENT_ICON[accent]}`}
          aria-hidden="true"
        >
          {icon}
        </span>
      </div>
      <p
        className={`mt-3 text-2xl font-semibold tracking-tight ${ACCENT_VALUE[accent]}`}
      >
        {value}
      </p>
      <p className="mt-1 text-xs text-[#64748B]">{subtitle}</p>
    </article>
  );
}
