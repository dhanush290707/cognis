import type { DisruptionAlert, MachineReading, ProductionLine } from "../../types";
import { getAlertLines } from "../../utils/formatters";
import { StatusBadge } from "../common/StatusBadge";

interface ProductionLineGridProps {
  lines: ProductionLine[];
  machines: MachineReading[];
  alerts: DisruptionAlert[];
}

export function ProductionLineGrid({
  lines,
  machines,
  alerts,
}: ProductionLineGridProps) {
  return (
    <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-[#10243A]">
            Production Line Health
          </h2>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Actual vs. target output across active plant lines
          </p>
        </div>
        <span className="text-xs font-medium text-[#64748B]">
          {lines.length} {lines.length === 1 ? "line" : "lines"}
        </span>
      </div>

      {lines.length === 0 ? (
        <p className="mt-4 text-xs text-[#64748B]">
          Production line metrics become available once a full plant snapshot is returned.
        </p>
      ) : (
        <div className="mt-4 divide-y divide-[#E2E8F0]">
          {lines.map((line) => {
            const lineMachines = machines.filter(
              (m) => m.production_line_id === line.production_line_id
            );
            const openLineAlerts = alerts.filter((a) => {
              if (a.status !== "open" && a.status !== "acknowledged") return false;
              const affectedLines = getAlertLines(a, null);
              return (
                affectedLines.includes(line.production_line_id) ||
                lineMachines.some((m) => m.machine_id === a.prediction.entity_id) ||
                a.prediction.entity_id === line.production_line_id
              );
            });

            const hasCritical =
              openLineAlerts.some((a) => a.prediction.risk_level === "critical") ||
              lineMachines.some(
                (m) => m.machine_status === "critical" || m.machine_status === "down"
              );
            const hasWarning =
              openLineAlerts.length > 0 ||
              lineMachines.some((m) => m.machine_status === "degraded");

            const lineStatus = hasCritical
              ? "critical"
              : hasWarning
                ? "degraded"
                : "operational";

            const perfPct =
              line.target_units_per_hour > 0
                ? Math.min(
                    100,
                    Math.round(
                      (line.actual_units_per_hour / line.target_units_per_hour) * 1000
                    ) / 10
                  )
                : 0;

            const barColor =
              perfPct >= 90
                ? "bg-[#16A34A]"
                : perfPct >= 75
                  ? "bg-amber-500"
                  : "bg-red-600";

            return (
              <div
                key={line.production_line_id}
                className="flex flex-col gap-2.5 py-3.5 first:pt-1 last:pb-0 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="text-sm font-semibold text-[#10243A]">
                      {line.name}
                    </span>
                    <StatusBadge value={lineStatus} />
                    <span className="text-xs text-[#64748B]">
                      {lineMachines.length} machines
                      {openLineAlerts.length > 0
                        ? ` · ${openLineAlerts.length} active ${
                            openLineAlerts.length === 1 ? "alert" : "alerts"
                          }`
                        : ""}
                    </span>
                  </div>
                  <div className="mt-2 h-1.5 w-full max-w-md overflow-hidden rounded-full bg-slate-100">
                    <div
                      className={`h-full rounded-full transition-all ${barColor}`}
                      style={{ width: `${Math.min(100, Math.max(0, perfPct))}%` }}
                    />
                  </div>
                </div>

                <div className="text-left sm:text-right">
                  <p className="text-sm font-semibold text-[#10243A]">
                    {perfPct.toFixed(1)}%
                  </p>
                  <p className="text-xs text-[#64748B]">
                    {line.actual_units_per_hour.toFixed(1)} /{" "}
                    {line.target_units_per_hour.toFixed(1)} units/hr
                  </p>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
