import type { MachineStatus, RiskLevel } from "../types";

interface StatusBadgeProps {
  level: RiskLevel | MachineStatus | string;
}

const STYLE_MAP: Record<string, string> = {
  critical: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  down: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  high: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  degraded: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  medium: "border-yellow-500/40 bg-yellow-500/15 text-yellow-200",
  operational: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  low: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
};

export function StatusBadge({ level }: StatusBadgeProps) {
  const normalized = level.toLowerCase();
  const classes =
    STYLE_MAP[normalized] ?? "border-slate-700 bg-slate-800 text-slate-300";

  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium uppercase ${classes}`}
    >
      {level}
    </span>
  );
}
