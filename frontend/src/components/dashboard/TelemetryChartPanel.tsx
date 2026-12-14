import { useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { MachineReading, TelemetrySamplePoint } from "../../types";

type TelemetryMetricKey =
  | "line_actual_units_per_hour"
  | "temperature_c"
  | "vibration_mm_s"
  | "cycle_time_seconds";

const METRIC_META: Record<
  TelemetryMetricKey,
  { label: string; unit: string; color: string }
> = {
  line_actual_units_per_hour: {
    label: "Line Throughput",
    unit: "units/hr",
    color: "#0D9488",
  },
  temperature_c: { label: "Temperature", unit: "°C", color: "#10243A" },
  vibration_mm_s: { label: "Vibration", unit: "mm/s", color: "#0D9488" },
  cycle_time_seconds: { label: "Cycle Time", unit: "s", color: "#10243A" },
};

interface TelemetryChartPanelProps {
  machines: MachineReading[];
  selectedMachineId: string | null;
  onSelectMachine: (id: string) => void;
  sessionHistory: Record<string, TelemetrySamplePoint[]>;
}

export function TelemetryChartPanel({
  machines,
  selectedMachineId,
  onSelectMachine,
  sessionHistory,
}: TelemetryChartPanelProps) {
  const [metric, setMetric] = useState<TelemetryMetricKey>(
    "line_actual_units_per_hour"
  );

  const activeMachineId =
    selectedMachineId && machines.some((m) => m.machine_id === selectedMachineId)
      ? selectedMachineId
      : (machines[0]?.machine_id ?? "");

  const points = activeMachineId ? sessionHistory[activeMachineId] ?? [] : [];
  const activeMachine = machines.find((m) => m.machine_id === activeMachineId);
  const metricInfo = METRIC_META[metric];

  return (
    <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-[#10243A]">
            Production &amp; Machine Telemetry
          </h2>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Session history from backend snapshots ({points.length}{" "}
            {points.length === 1 ? "sample" : "samples"} recorded)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label htmlFor="telemetry-machine-select" className="visually-hidden">
            Select machine
          </label>
          <select
            id="telemetry-machine-select"
            value={activeMachineId}
            onChange={(e) => onSelectMachine(e.target.value)}
            disabled={machines.length === 0}
            className="rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#10243A]"
          >
            {machines.map((m) => (
              <option key={m.machine_id} value={m.machine_id}>
                {m.machine_id} ({m.production_line_id})
              </option>
            ))}
          </select>

          <label htmlFor="telemetry-metric-select" className="visually-hidden">
            Select telemetry metric
          </label>
          <select
            id="telemetry-metric-select"
            value={metric}
            onChange={(e) => setMetric(e.target.value as TelemetryMetricKey)}
            className="rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#10243A]"
          >
            {Object.entries(METRIC_META).map(([key, info]) => (
              <option key={key} value={key}>
                {info.label} ({info.unit})
              </option>
            ))}
          </select>
        </div>
      </div>

      {activeMachine ? (
        <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-2 border-y border-[#E2E8F0] py-2.5 text-xs text-[#64748B]">
          <span>
            Temperature:{" "}
            <strong className="font-semibold text-[#10243A]">
              {activeMachine.temperature_c.toFixed(1)} °C
            </strong>
          </span>
          <span>
            Vibration:{" "}
            <strong className="font-semibold text-[#10243A]">
              {activeMachine.vibration_mm_s.toFixed(2)} mm/s
            </strong>
          </span>
          <span>
            Cycle time:{" "}
            <strong className="font-semibold text-[#10243A]">
              {activeMachine.cycle_time_seconds.toFixed(1)} s
            </strong>
          </span>
          <span>
            Since service:{" "}
            <strong className="font-semibold text-[#10243A]">
              {activeMachine.hours_since_maintenance.toFixed(0)} h
            </strong>
          </span>
        </div>
      ) : null}

      <div className="mt-4 h-64 w-full">
        {points.length === 0 ? (
          <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-[#E2E8F0] bg-[#F8FAFC] text-xs text-[#64748B]">
            Waiting for machine telemetry readings from backend.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={points}
              margin={{ top: 8, right: 16, bottom: 4, left: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis
                dataKey="label"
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
                width={48}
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
                formatter={(val: unknown) => {
                  const num = typeof val === "number" ? val : Number(val ?? 0);
                  return [`${num.toFixed(2)} ${metricInfo.unit}`, metricInfo.label];
                }}
              />
              <Line
                type="monotone"
                dataKey={metric}
                name={metricInfo.label}
                stroke={metricInfo.color}
                strokeWidth={2}
                dot={{ r: 3, fill: metricInfo.color, strokeWidth: 0 }}
                activeDot={{ r: 5, fill: metricInfo.color }}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}
