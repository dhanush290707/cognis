import { CheckCircle2, Star, XCircle } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { AlertStatus, Intervention } from "../../types";
import { canApproveIntervention, formatINR } from "../../utils/formatters";
import { EmptyState } from "../common/EmptyState";

interface InterventionComparisonTableProps {
  interventions: Intervention[];
  baselineLossInr: number;
  recommendedInterventionId: string | null;
  alertStatus: AlertStatus;
  onRequestApprove: (intervention: Intervention) => void;
}

export function InterventionComparisonTable({
  interventions,
  baselineLossInr,
  recommendedInterventionId,
  alertStatus,
  onRequestApprove,
}: InterventionComparisonTableProps) {
  if (interventions.length === 0) {
    return (
      <EmptyState
        icon={<XCircle className="h-5 w-5" />}
        title="No Evaluated Interventions"
        description="What-if intervention options become available once the Decision Engine completes impact evaluation for this alert."
      />
    );
  }

  const chartData = [
    {
      name: "Unmitigated",
      totalCost: baselineLossInr,
      kind: "baseline",
    },
    ...interventions.map((item) => ({
      name: item.intervention_id,
      totalCost: item.estimated_total_cost,
      kind: !item.feasible
        ? "infeasible"
        : item.intervention_id === recommendedInterventionId
          ? "recommended"
          : "feasible",
    })),
  ];

  const isAlreadyApproved = alertStatus === "approved";

  return (
    <section className="space-y-4 rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[#10243A]">
            What-If Intervention Comparison
          </h3>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Baseline exposure ({formatINR(baselineLossInr)}) vs. evaluated intervention total costs
          </p>
        </div>
        {isAlreadyApproved ? (
          <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
            Approved (Simulated)
          </span>
        ) : null}
      </div>

      {/* Light-Theme Cost Comparison Bar Chart */}
      <div className="h-52 w-full rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={chartData}
            margin={{ top: 8, right: 16, bottom: 4, left: 8 }}
          >
            <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
            <XAxis
              dataKey="name"
              stroke="#64748B"
              fontSize={11}
              tickLine={false}
              axisLine={{ stroke: "#E2E8F0" }}
            />
            <YAxis
              stroke="#64748B"
              fontSize={11}
              tickLine={false}
              axisLine={{ stroke: "#E2E8F0" }}
              tickFormatter={(v: number) => `₹${Math.round(v / 1000)}k`}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "#FFFFFF",
                borderColor: "#E2E8F0",
                borderRadius: "8px",
                color: "#10243A",
                fontSize: "12px",
                boxShadow: "0 4px 12px rgba(16, 36, 58, 0.08)",
              }}
              formatter={(value: unknown) => {
                const num = typeof value === "number" ? value : Number(value ?? 0);
                return [formatINR(num), "Total Cost"];
              }}
            />
            <Bar dataKey="totalCost" radius={[6, 6, 0, 0]} isAnimationActive={false}>
              {chartData.map((entry, idx) => {
                const fill =
                  entry.kind === "baseline"
                    ? "#DC2626"
                    : entry.kind === "recommended"
                      ? "#0D9488"
                      : entry.kind === "infeasible"
                        ? "#CBD5E1"
                        : "#10243A";
                return <Cell key={`cell-${idx}`} fill={fill} />;
              })}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Minimal Legend */}
      <div className="flex flex-wrap items-center gap-4 text-xs text-[#64748B]">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-[#DC2626]" aria-hidden="true" />
          Baseline Exposure
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-[#0D9488]" aria-hidden="true" />
          Recommended
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-[#10243A]" aria-hidden="true" />
          Feasible Alternative
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-[#CBD5E1]" aria-hidden="true" />
          Infeasible
        </span>
      </div>

      {/* Semantic Comparison Table */}
      <div
        tabIndex={0}
        role="region"
        aria-labelledby="interventions-table-caption"
        className="table-wrapper"
      >
        <table className="w-full text-left text-xs">
          <caption
            id="interventions-table-caption"
            className="visually-hidden"
          >
            What-if intervention costs, residual losses, net savings, feasibility, and approval actions
          </caption>
          <thead className="border-b border-[#E2E8F0] text-xs font-medium text-[#64748B]">
            <tr>
              <th scope="col" className="py-2.5 pr-4">Intervention</th>
              <th scope="col" className="py-2.5 pr-4">Feasibility</th>
              <th scope="col" className="py-2.5 pr-4">Action Cost</th>
              <th scope="col" className="py-2.5 pr-4">Residual Loss</th>
              <th scope="col" className="py-2.5 pr-4">Total Cost</th>
              <th scope="col" className="py-2.5 pr-4">Net Savings</th>
              <th scope="col" className="py-2.5 pr-4">Delay</th>
              <th scope="col" className="py-2.5 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E2E8F0]">
            {interventions.map((item) => {
              const isRecommended =
                item.intervention_id === recommendedInterventionId;
              const approvable =
                !isAlreadyApproved && canApproveIntervention(item);

              return (
                <tr
                  key={item.intervention_id}
                  className={
                    isRecommended
                      ? "bg-teal-50/40"
                      : !item.feasible
                        ? "bg-slate-50/70 opacity-80"
                        : "hover:bg-[#F8FAFC]"
                  }
                >
                  <th scope="row" className="py-3 pr-4 align-top font-normal">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-semibold text-[#10243A]">
                        {item.title}
                      </span>
                      {isRecommended ? (
                        <span className="inline-flex items-center gap-1 rounded-full border border-teal-200 bg-teal-50 px-2 py-0.5 text-[11px] font-medium text-[#0F766E]">
                          <Star className="h-2.5 w-2.5" aria-hidden="true" />
                          Recommended
                        </span>
                      ) : null}
                    </div>
                    <p className="mt-0.5 text-xs text-[#64748B]">
                      {item.description}
                    </p>
                  </th>
                  <td className="py-3 pr-4 align-top">
                    {item.feasible ? (
                      <span className="inline-flex items-center gap-1 font-medium text-emerald-700">
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        Feasible
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 font-medium text-red-700">
                        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                        Infeasible
                      </span>
                    )}
                    <p className="mt-0.5 max-w-44 text-xs text-[#64748B]">
                      {item.feasibility_reason}
                    </p>
                  </td>
                  <td className="py-3 pr-4 align-top text-[#10243A]">
                    {formatINR(item.intervention_cost)}
                  </td>
                  <td className="py-3 pr-4 align-top text-[#10243A]">
                    {formatINR(item.estimated_residual_loss)}
                  </td>
                  <td className="py-3 pr-4 align-top font-semibold text-[#10243A]">
                    {formatINR(item.estimated_total_cost)}
                  </td>
                  <td
                    className={`py-3 pr-4 align-top font-semibold ${
                      item.estimated_savings < 0
                        ? "text-red-700"
                        : item.estimated_savings > 0
                          ? "text-emerald-700"
                          : "text-[#64748B]"
                    }`}
                  >
                    {formatINR(item.estimated_savings)}
                  </td>
                  <td className="py-3 pr-4 align-top text-[#64748B]">
                    {item.estimated_delay_minutes} min
                  </td>
                  <td className="py-3 align-top text-right">
                    <button
                      type="button"
                      disabled={!approvable}
                      onClick={() => onRequestApprove(item)}
                      className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                        approvable
                          ? isRecommended
                            ? "bg-[#0D9488] text-white hover:bg-[#0F766E]"
                            : "bg-[#10243A] text-white hover:bg-[#1E3A5F]"
                          : "cursor-not-allowed border border-[#E2E8F0] bg-slate-100 text-[#94A3B8]"
                      }`}
                    >
                      {isAlreadyApproved
                        ? "Approved"
                        : !item.feasible
                          ? "Infeasible"
                          : "Approve"}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
