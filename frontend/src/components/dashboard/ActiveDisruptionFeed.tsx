import { ArrowRight, CheckCircle2 } from "lucide-react";
import type { DisruptionAlert } from "../../types";
import {
  formatDisruptionType,
  formatINR,
  formatTimestamp,
  hasMachineAnomalyEvidence,
} from "../../utils/formatters";
import { EmptyState } from "../common/EmptyState";
import { StatusBadge } from "../common/StatusBadge";

interface ActiveDisruptionFeedProps {
  alerts: DisruptionAlert[];
  decisionEnginePending: boolean;
  onViewAnalysis: (alertId: string) => void;
}

const SEVERITY_BORDER: Record<string, string> = {
  critical: "border-l-red-500",
  high: "border-l-amber-500",
  medium: "border-l-[#0D9488]",
  low: "border-l-slate-300",
};

export function ActiveDisruptionFeed({
  alerts,
  decisionEnginePending,
  onViewAnalysis,
}: ActiveDisruptionFeedProps) {
  return (
    <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-[#10243A]">
            Disruptions Requiring Attention
          </h2>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Click any card to open full analysis in Workspace
          </p>
        </div>
        <span className="text-xs font-medium text-[#64748B]">
          {alerts.length} {alerts.length === 1 ? "alert" : "alerts"}
        </span>
      </div>

      <div className="mt-4">
        {decisionEnginePending && alerts.length === 0 ? (
          <EmptyState
            icon={<CheckCircle2 className="h-5 w-5" />}
            tone="warning"
            title="Live Alerts Pending Decision Engine"
            description="Machine monitoring remains active; full disruption assembly awaits Decision Engine integration."
          />
        ) : alerts.length === 0 ? (
          <EmptyState
            icon={<CheckCircle2 className="h-5 w-5 text-emerald-600" />}
            title="Operating Normally"
            description="No machine, material, workforce, or quality disruptions require intervention."
          />
        ) : (
          <ul className="space-y-2.5">
            {alerts.slice(0, 5).map((alert) => {
              const pred = alert.prediction;
              const categoryLabel = formatDisruptionType(
                pred.disruption_type,
                hasMachineAnomalyEvidence(pred)
              );
              const evidence =
                pred.contributing_factors[0] ?? "Telemetry anomaly flagged";
              const leftBorder =
                SEVERITY_BORDER[pred.risk_level] ?? "border-l-slate-300";

              return (
                <li key={alert.alert_id}>
                  <button
                    type="button"
                    onClick={() => onViewAnalysis(alert.alert_id)}
                    className={`w-full rounded-lg border border-[#E2E8F0] border-l-[3px] ${leftBorder} bg-white p-3.5 text-left transition hover:border-slate-300 hover:bg-[#F8FAFC]`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-[#10243A]">
                          {pred.entity_id}
                        </span>
                        <span className="text-xs text-[#64748B]">
                          {categoryLabel}
                        </span>
                      </div>
                      <StatusBadge value={pred.risk_level} />
                    </div>

                    <p className="mt-1.5 line-clamp-2 text-xs text-[#64748B]">
                      {evidence}
                    </p>

                    <div className="mt-2.5 flex items-center justify-between gap-2 text-xs">
                      <span className="text-[#64748B]">
                        {formatTimestamp(pred.timestamp)}
                        {!decisionEnginePending &&
                        alert.business_impact.estimated_financial_loss > 0
                          ? ` · Est. ${formatINR(alert.business_impact.estimated_financial_loss)}`
                          : ""}
                      </span>
                      <span className="inline-flex items-center gap-1 font-medium text-[#0D9488]">
                        <span>Open in Workspace</span>
                        <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </span>
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}
