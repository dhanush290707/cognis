import { ArrowRight } from "lucide-react";
import type { BusinessImpact } from "../../types";
import { formatINR } from "../../utils/formatters";

interface CascadingImpactGraphProps {
  rootEntityId: string;
  impact: BusinessImpact;
  dependencyPath?: string[];
  decisionEnginePending?: boolean;
}

export function CascadingImpactGraph({
  rootEntityId,
  impact,
  dependencyPath,
  decisionEnginePending = false,
}: CascadingImpactGraphProps) {
  const lines = impact.affected_production_lines;
  const orders = impact.affected_customer_orders;

  return (
    <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[#10243A]">
            Cascading Dependency Propagation
          </h3>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Downstream operational blast radius from originating entity to customer orders
          </p>
        </div>
        {dependencyPath && dependencyPath.length > 0 ? (
          <span className="rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-0.5 text-xs text-[#64748B]">
            {dependencyPath.join(" → ")}
          </span>
        ) : null}
      </div>

      <div className="mt-4 flex flex-col items-stretch gap-2.5 lg:flex-row lg:items-center">
        {/* Stage 1: Root Entity */}
        <div className="flex-1 rounded-lg border border-red-200 bg-red-50/60 p-3.5">
          <p className="text-xs font-medium text-red-700">1. Root Entity</p>
          <p className="mt-1 text-sm font-semibold text-[#10243A]">
            {rootEntityId}
          </p>
          <p className="mt-0.5 text-xs text-[#64748B]">Originating disruption</p>
        </div>

        <ArrowRight
          className="mx-auto h-4 w-4 shrink-0 rotate-90 text-[#94A3B8] lg:rotate-0"
          aria-hidden="true"
        />

        {/* Stage 2: Production Lines */}
        <div className="flex-1 rounded-lg border border-amber-200 bg-amber-50/50 p-3.5">
          <p className="text-xs font-medium text-amber-800">
            2. Production Lines ({lines.length})
          </p>
          {lines.length > 0 ? (
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {lines.map((lineId) => (
                <span
                  key={lineId}
                  className="rounded-md border border-amber-200 bg-white px-2 py-0.5 text-xs font-semibold text-[#10243A]"
                >
                  {lineId}
                </span>
              ))}
            </div>
          ) : (
            <p className="mt-1 text-xs text-[#64748B]">
              {decisionEnginePending ? "Pending Decision Engine" : "No downstream lines"}
            </p>
          )}
        </div>

        <ArrowRight
          className="mx-auto h-4 w-4 shrink-0 rotate-90 text-[#94A3B8] lg:rotate-0"
          aria-hidden="true"
        />

        {/* Stage 3: Customer Orders */}
        <div className="flex-1 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
          <p className="text-xs font-medium text-[#10243A]">
            3. Customer Orders ({orders.length})
          </p>
          {orders.length > 0 ? (
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {orders.map((ordId) => (
                <span
                  key={ordId}
                  className="rounded-md border border-[#E2E8F0] bg-white px-2 py-0.5 text-xs font-semibold text-[#10243A]"
                >
                  {ordId}
                </span>
              ))}
            </div>
          ) : (
            <p className="mt-1 text-xs text-[#64748B]">
              {decisionEnginePending ? "Pending Decision Engine" : "No affected orders"}
            </p>
          )}
        </div>

        <ArrowRight
          className="mx-auto h-4 w-4 shrink-0 rotate-90 text-[#94A3B8] lg:rotate-0"
          aria-hidden="true"
        />

        {/* Stage 4: Quantified Business Impact */}
        <div className="flex-1 rounded-lg border border-teal-200 bg-teal-50/50 p-3.5">
          <p className="text-xs font-medium text-[#0F766E]">4. Business Impact</p>
          {decisionEnginePending && impact.estimated_financial_loss === 0 ? (
            <p className="mt-1 text-xs font-medium text-amber-800">
              Pending Decision Engine
            </p>
          ) : (
            <>
              <p className="mt-1 text-sm font-semibold text-[#10243A]">
                {formatINR(impact.estimated_financial_loss)}
              </p>
              <p className="mt-0.5 text-xs text-[#64748B]">
                {impact.estimated_downtime_hours.toFixed(1)}h downtime ·{" "}
                {Math.round(impact.estimated_units_lost)} units lost
              </p>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
