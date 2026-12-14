import type {
  AlertStatus,
  MachineStatus,
  OrderPriority,
  RiskLevel,
} from "../../types";

interface StatusBadgeProps {
  value: RiskLevel | MachineStatus | AlertStatus | OrderPriority | string;
  labelOverride?: string;
}

const BADGE_CLASSES: Record<string, { box: string; dot: string }> = {
  critical: {
    box: "border-red-200 bg-red-50 text-red-700",
    dot: "bg-red-600",
  },
  down: {
    box: "border-red-200 bg-red-50 text-red-700",
    dot: "bg-red-600",
  },
  high: {
    box: "border-amber-200 bg-amber-50 text-amber-800",
    dot: "bg-amber-500",
  },
  degraded: {
    box: "border-amber-200 bg-amber-50 text-amber-800",
    dot: "bg-amber-500",
  },
  open: {
    box: "border-amber-200 bg-amber-50 text-amber-800",
    dot: "bg-amber-500",
  },
  medium: {
    box: "border-slate-200 bg-slate-100 text-[#10243A]",
    dot: "bg-[#0D9488]",
  },
  acknowledged: {
    box: "border-teal-200 bg-teal-50 text-[#0F766E]",
    dot: "bg-[#0D9488]",
  },
  maintenance: {
    box: "border-teal-200 bg-teal-50 text-[#0F766E]",
    dot: "bg-[#0D9488]",
  },
  operational: {
    box: "border-emerald-200 bg-emerald-50 text-emerald-700",
    dot: "bg-emerald-600",
  },
  approved: {
    box: "border-emerald-200 bg-emerald-50 text-emerald-700",
    dot: "bg-emerald-600",
  },
  resolved: {
    box: "border-emerald-200 bg-emerald-50 text-emerald-700",
    dot: "bg-emerald-600",
  },
  low: {
    box: "border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]",
    dot: "bg-[#64748B]",
  },
  dismissed: {
    box: "border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]",
    dot: "bg-[#94A3B8]",
  },
};

export function StatusBadge({ value, labelOverride }: StatusBadgeProps) {
  const key = value.toLowerCase();
  const style = BADGE_CLASSES[key] ?? {
    box: "border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]",
    dot: "bg-[#64748B]",
  };
  const label = (labelOverride ?? value).replace(/_/g, " ");
  const formatted = label.charAt(0).toUpperCase() + label.slice(1);

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${style.box}`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${style.dot}`}
        aria-hidden="true"
      />
      <span>{formatted}</span>
    </span>
  );
}
