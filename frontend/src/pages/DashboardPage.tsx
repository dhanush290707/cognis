import { AlertTriangle, Cpu, Gauge, IndianRupee } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { KpiCard, PlaceholderPanel, StatusBadge } from "../components";
import type { NavSection } from "../components";
import type { DashboardResponse } from "../types";

interface DashboardPageProps {
  activeSection: NavSection;
  data: DashboardResponse | null;
  loading: boolean;
  error: string | null;
}

export function DashboardPage({
  activeSection,
  data,
  loading,
  error,
}: DashboardPageProps) {
  if (loading && !data) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-sm text-slate-300">
        Loading PlantPulse AI dashboard scaffold...
      </div>
    );
  }

  if (error && !data) {
    return (
      <div
        role="alert"
        className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-6 text-sm text-rose-200"
      >
        <p className="font-semibold">Backend connection error</p>
        <p className="mt-1">{error}</p>
      </div>
    );
  }

  if (!data) return null;

  const lineThroughputData = data.snapshot.production_lines.map((line) => ({
    line: line.production_line_id,
    target: line.target_units_per_hour,
    actual: line.actual_units_per_hour,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1
            id="page-title"
            tabIndex={-1}
            className="text-2xl font-semibold tracking-tight text-white"
          >
            Plant Operations Control Tower
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Active view: <span className="font-medium text-slate-200">{activeSection}</span>{" "}
            · Source: <code className="text-sky-300">{data.data_source}</code>
          </p>
        </div>
      </div>

      {/* KPI Card Row */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          title="Overall Plant OEE"
          value={`${data.kpis.overall_oee_percent.toFixed(1)}%`}
          subtitle="Target vs actual throughput ratio"
          icon={<Gauge className="h-4 w-4" aria-hidden="true" />}
        />
        <KpiCard
          title="Active Disruption Alerts"
          value={String(data.kpis.active_alerts_count)}
          subtitle="Prioritized open/acknowledged alerts"
          icon={<AlertTriangle className="h-4 w-4" aria-hidden="true" />}
        />
        <KpiCard
          title="Critical Machines"
          value={String(data.kpis.critical_machines_count)}
          subtitle={`Out of ${data.snapshot.machine_readings.length} monitored machines`}
          icon={<Cpu className="h-4 w-4" aria-hidden="true" />}
        />
        <KpiCard
          title="Expected Exposure (INR)"
          value={`₹${data.kpis.total_expected_loss_inr.toLocaleString("en-IN")}`}
          subtitle="Probability-weighted operational risk"
          icon={<IndianRupee className="h-4 w-4" aria-hidden="true" />}
        />
      </div>

      {/* Recharts Throughput Placeholder */}
      <PlaceholderPanel
        title="Production Line Throughput (Scaffold Chart)"
        description="TODO (Member 5): Expand with interactive KPI trends, live polling, and disruption overlays."
      >
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={lineThroughputData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="line" stroke="#94a3b8" fontSize={12} />
              <YAxis stroke="#94a3b8" fontSize={12} />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f172a",
                  borderColor: "#334155",
                  color: "#f8fafc",
                }}
              />
              <Bar dataKey="target" name="Target (u/hr)" fill="#38bdf8" radius={[4, 4, 0, 0]} />
              <Bar dataKey="actual" name="Actual (u/hr)" fill="#10b981" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </PlaceholderPanel>

      {/* Alerts & Machine Health Placeholders */}
      <div className="grid gap-6 lg:grid-cols-2">
        <PlaceholderPanel
          title="Prioritized Disruption Alerts"
          description="TODO (Member 5): Add cascading impact drawer, what-if comparison, and intervention approval workflow."
        >
          <ul className="space-y-3">
            {data.top_alerts.map((alert) => (
              <li
                key={alert.alert_id}
                className="rounded-lg border border-slate-800 bg-slate-950/60 p-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium text-white">
                    {alert.prediction.entity_id} · {alert.prediction.disruption_type}
                  </span>
                  <StatusBadge level={alert.prediction.risk_level} />
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  Probability:{" "}
                  {alert.prediction.probability !== null
                    ? `${Math.round(alert.prediction.probability * 100)}%`
                    : "Unavailable"}{" "}
                  · Expected Loss: ₹
                  {(
                    alert.business_impact.expected_financial_loss ??
                    alert.business_impact.estimated_financial_loss
                  ).toLocaleString("en-IN")}
                </p>
              </li>
            ))}
          </ul>
        </PlaceholderPanel>

        <PlaceholderPanel
          title="Machine Health Telemetry Matrix"
          description="TODO (Member 5): Build full 9-machine sensor cards, scenario injector controls, and AI recommendation panel."
        >
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <caption className="visually-hidden">
                Machine telemetry readings across three production lines
              </caption>
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th scope="col" className="py-2 pr-3">
                    Machine
                  </th>
                  <th scope="col" className="py-2 pr-3">
                    Line
                  </th>
                  <th scope="col" className="py-2 pr-3">
                    Temp (°C)
                  </th>
                  <th scope="col" className="py-2 pr-3">
                    Vib (mm/s)
                  </th>
                  <th scope="col" className="py-2">
                    Status
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {data.snapshot.machine_readings.map((machine) => (
                  <tr key={machine.machine_id}>
                    <td className="py-2 pr-3 font-medium text-slate-200">
                      {machine.machine_id}
                    </td>
                    <td className="py-2 pr-3 text-slate-400">
                      {machine.production_line_id}
                    </td>
                    <td className="py-2 pr-3 text-slate-300">
                      {machine.temperature_c.toFixed(1)}
                    </td>
                    <td className="py-2 pr-3 text-slate-300">
                      {machine.vibration_mm_s.toFixed(1)}
                    </td>
                    <td className="py-2">
                      <StatusBadge level={machine.machine_status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </PlaceholderPanel>
      </div>
    </div>
  );
}
