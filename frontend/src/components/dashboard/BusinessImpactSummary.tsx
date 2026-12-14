import { ArrowRight, Clock } from "lucide-react";
import type { DisruptionAlert } from "../../types";
import { formatDisruptionType, formatINR } from "../../utils/formatters";
import { EmptyState } from "../common/EmptyState";
import { StatusBadge } from "../common/StatusBadge";

interface BusinessImpactSummaryProps {
  alerts: DisruptionAlert[];
  decisionEnginePending: boolean;
  onOpenDecisionCenter: (alertId: string) => void;
}

export function BusinessImpactSummary({
  alerts,
  decisionEnginePending,
  onOpenDecisionCenter,
}: BusinessImpactSummaryProps) {
  if (decisionEnginePending) {
    return (
      <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
        <h2 className="text-base font-semibold text-[#10243A]">
          Business Impact Summary
        </h2>
        <div className="mt-3">
          <EmptyState
            icon={<Clock className="h-5 w-5" />}
            tone="warning"
            title="Decision Engine Pending"
            description="Financial loss and intervention savings will appear once Decision Engine calculations are integrated."
          />
        </div>
      </section>
    );
  }

  return (
    <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
      <div>
        <h2 className="text-base font-semibold text-[#10243A]">
          Estimated Business Impact
        </h2>
        <p className="mt-0.5 text-xs text-[#64748B]">
          Shown per alert to avoid double-counting shared lines and customer orders
        </p>
      </div>

      {alerts.length === 0 ? (
        <p className="mt-4 text-xs text-[#64748B]">
          No financial exposure currently reported.
        </p>
      ) : (
        <div className="mt-4 divide-y divide-[#E2E8F0]">
          {alerts.slice(0, 3).map((alert) => {
            const imp = alert.business_impact;
            return (
              <div key={alert.alert_id} className="py-3 first:pt-1 last:pb-0">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-[#10243A]">
                      {alert.prediction.entity_id}
                    </span>
                    <span className="text-xs text-[#64748B]">
                      {formatDisruptionType(alert.prediction.disruption_type)}
                    </span>
                  </div>
                  <StatusBadge value={alert.prediction.risk_level} />
                </div>

                <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-[#64748B]">
                  <span>
                    Lines:{" "}
                    <strong className="font-medium text-[#10243A]">
                      {imp.affected_production_lines.join(", ") || "None"}
                    </strong>{" "}
                    · Downtime:{" "}
                    <strong className="font-medium text-[#10243A]">
                      {imp.estimated_downtime_hours.toFixed(1)} h
                    </strong>
                  </span>
                  <span className="font-semibold text-[#10243A]">
                    {formatINR(imp.estimated_financial_loss)}
                  </span>
                </div>

                <div className="mt-2 flex justify-end">
                  <button
                    type="button"
                    onClick={() => onOpenDecisionCenter(alert.alert_id)}
                    className="inline-flex items-center gap-1 text-xs font-medium text-[#0D9488] hover:text-[#0F766E]"
                  >
                    <span>Review Interventions</span>
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
