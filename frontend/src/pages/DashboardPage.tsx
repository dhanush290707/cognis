import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Gauge,
  GitBranch,
  IndianRupee,
  Loader2,
  Play,
  Sliders,
  Sparkles,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { KpiCard, StatusBadge } from "../components";
import type { NavSection } from "../components";
import { api } from "../services/api";
import type {
  AIRecommendation,
  AlertImpactResponse,
  DashboardResponse,
  DisruptionAlert,
  MachineReading,
  ScenarioType,
  SimulateResponse,
} from "../types";

interface DashboardPageProps {
  activeSection: NavSection;
  data: DashboardResponse | null;
  loading: boolean;
  error: string | null;
  onRefresh: () => Promise<void>;
}

export function DashboardPage({
  activeSection,
  data,
  loading,
  error,
  onRefresh,
}: DashboardPageProps) {
  const [machines, setMachines] = useState<MachineReading[] | null>(null);
  const [alerts, setAlerts] = useState<DisruptionAlert[] | null>(null);
  const [selectedAlertId, setSelectedAlertId] = useState<string>("");

  const [impactData, setImpactData] = useState<AlertImpactResponse | null>(null);
  const [simData, setSimData] = useState<SimulateResponse | null>(null);
  const [recData, setRecData] = useState<AIRecommendation | null>(null);

  const [actionLoading, setActionLoading] = useState<{
    impact?: boolean;
    simulate?: boolean;
    recommend?: boolean;
    approve?: boolean;
    scenario?: boolean;
  }>({});
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  // Scenario injection controls
  const [scenarioType, setScenarioType] = useState<ScenarioType>("machine_degradation");
  const [scenarioEntity, setScenarioEntity] = useState<string>("M-A2");
  const [scenarioSeverity, setScenarioSeverity] = useState<number>(0.85);

  const effectiveMachines = machines ?? data?.snapshot.machine_readings ?? [];
  const effectiveAlerts = alerts ?? data?.top_alerts ?? [];

  // Sync section-specific GET /api/machines & GET /api/alerts fetches
  useEffect(() => {
    if (!data) return;
    if (activeSection === "machines") {
      void api
        .getMachines()
        .then((res) => setMachines(res.machines))
        .catch(() => {
          // Keep snapshot machines if dedicated call fails
        });
    } else if (
      activeSection === "alerts" ||
      activeSection === "impact" ||
      activeSection === "what-if" ||
      activeSection === "ai-advice"
    ) {
      void api
        .getAlerts()
        .then((res) => setAlerts(res.alerts))
        .catch(() => {
          // Keep top_alerts if dedicated call fails
        });
    }
  }, [activeSection, data]);

  // Keep a valid selected alert whenever alerts change
  useEffect(() => {
    if (effectiveAlerts.length === 0) {
      setSelectedAlertId("");
      setImpactData(null);
      setSimData(null);
      setRecData(null);
      return;
    }
    const stillExists = effectiveAlerts.some((a) => a.alert_id === selectedAlertId);
    if (!stillExists) {
      setSelectedAlertId(effectiveAlerts[0].alert_id);
    }
  }, [effectiveAlerts, selectedAlertId]);

  const selectedAlert =
    effectiveAlerts.find((a) => a.alert_id === selectedAlertId) ?? effectiveAlerts[0] ?? null;

  // Load cascading impact, simulation, and recommendation when selectedAlertId changes
  useEffect(() => {
    if (!selectedAlertId) return;
    let cancelled = false;

    const loadDetails = async () => {
      setActionError(null);
      setActionLoading((prev) => ({
        ...prev,
        impact: true,
        simulate: true,
        recommend: true,
      }));
      try {
        const [impactRes, simRes] = await Promise.all([
          api.getAlertImpact(selectedAlertId),
          api.simulateInterventions({ alert_id: selectedAlertId }),
        ]);
        if (!cancelled) {
          setImpactData(impactRes);
          setSimData(simRes);
        }
      } catch (err) {
        if (!cancelled) {
          setActionError(
            err instanceof Error ? err.message : "Failed to load alert impact/simulation."
          );
        }
      } finally {
        if (!cancelled) {
          setActionLoading((prev) => ({ ...prev, impact: false, simulate: false }));
        }
      }

      if (selectedAlert?.recommendation) {
        if (!cancelled) {
          setRecData(selectedAlert.recommendation);
          setActionLoading((prev) => ({ ...prev, recommend: false }));
        }
      } else {
        try {
          const recRes = await api.generateRecommendation({ alert_id: selectedAlertId });
          if (!cancelled) {
            setRecData(recRes.recommendation);
          }
        } catch {
          if (!cancelled) {
            setRecData(null);
          }
        } finally {
          if (!cancelled) {
            setActionLoading((prev) => ({ ...prev, recommend: false }));
          }
        }
      }
    };

    void loadDetails();
    return () => {
      cancelled = true;
    };
  }, [selectedAlertId, selectedAlert?.recommendation]);

  const handleGenerateRecommendation = async () => {
    if (!selectedAlert) return;
    setActionError(null);
    setActionSuccess(null);
    setActionLoading((prev) => ({ ...prev, recommend: true }));
    try {
      const res = await api.generateRecommendation({ alert_id: selectedAlert.alert_id });
      setRecData(res.recommendation);
      setActionSuccess("AI recommendation updated.");
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to generate AI recommendation."
      );
    } finally {
      setActionLoading((prev) => ({ ...prev, recommend: false }));
    }
  };

  const handleRunSimulation = async () => {
    if (!selectedAlert) return;
    setActionError(null);
    setActionSuccess(null);
    setActionLoading((prev) => ({ ...prev, simulate: true }));
    try {
      const res = await api.simulateInterventions({ alert_id: selectedAlert.alert_id });
      setSimData(res);
      setActionSuccess("What-if intervention comparison updated.");
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to run what-if simulation."
      );
    } finally {
      setActionLoading((prev) => ({ ...prev, simulate: false }));
    }
  };

  const handleApproveIntervention = async (interventionId: string) => {
    if (!selectedAlert) return;
    setActionError(null);
    setActionSuccess(null);
    setActionLoading((prev) => ({ ...prev, approve: true }));
    try {
      const res = await api.approveIntervention(selectedAlert.alert_id, {
        intervention_id: interventionId,
        approved_by: "Plant Manager",
        notes: "Approved from PlantPulse AI Operations Console",
      });
      setActionSuccess(res.message);
      setAlerts(null);
      await onRefresh();
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to approve intervention."
      );
    } finally {
      setActionLoading((prev) => ({ ...prev, approve: false }));
    }
  };

  const handleInjectScenario = async () => {
    setActionError(null);
    setActionSuccess(null);
    setActionLoading((prev) => ({ ...prev, scenario: true }));
    try {
      const res = await api.injectScenario({
        scenario_type: scenarioType,
        entity_id: scenarioEntity,
        severity: scenarioSeverity,
      });
      setMachines(res.snapshot.machine_readings);
      setAlerts(res.generated_alerts);
      if (res.generated_alerts.length > 0) {
        setSelectedAlertId(res.generated_alerts[0].alert_id);
      }
      setActionSuccess(res.message);
      await onRefresh();
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to inject disruption scenario."
      );
    } finally {
      setActionLoading((prev) => ({ ...prev, scenario: false }));
    }
  };

  if (loading && !data) {
    return (
      <div className="flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-sm text-slate-300">
        <Loader2 className="h-4 w-4 animate-spin text-sky-400" aria-hidden="true" />
        <span>Loading live manufacturing control tower...</span>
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

  if (!data) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-sm text-slate-400">
        No plant telemetry available yet.
      </div>
    );
  }

  const lineThroughputData = data.snapshot.production_lines.map((line) => ({
    line: line.production_line_id,
    target: line.target_units_per_hour,
    actual: line.actual_units_per_hour,
  }));

  const showOverview = activeSection === "overview";
  const showMachines = showOverview || activeSection === "machines";
  const showAlerts =
    showOverview ||
    activeSection === "alerts" ||
    activeSection === "impact" ||
    activeSection === "what-if" ||
    activeSection === "ai-advice";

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

      {error ? (
        <div
          role="alert"
          className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-xs text-amber-200"
        >
          Background refresh warning: {error}
        </div>
      ) : null}

      {actionError ? (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-200"
        >
          {actionError}
        </div>
      ) : null}

      {actionSuccess ? (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-200"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{actionSuccess}</span>
        </div>
      ) : null}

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
          subtitle={`Out of ${effectiveMachines.length} monitored machines`}
          icon={<Cpu className="h-4 w-4" aria-hidden="true" />}
        />
        <KpiCard
          title="Expected Exposure (INR)"
          value={`₹${data.kpis.total_expected_loss_inr.toLocaleString("en-IN")}`}
          subtitle="Probability-weighted operational risk"
          icon={<IndianRupee className="h-4 w-4" aria-hidden="true" />}
        />
      </div>

      {/* Production Line Throughput Chart */}
      {showOverview ? (
        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-white">
                Production Line Throughput
              </h2>
              <p className="mt-0.5 text-xs text-slate-400">
                Real-time target vs. actual units per hour across manufacturing lines.
              </p>
            </div>
          </div>
          <div className="mt-4 h-64 w-full">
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
        </section>
      ) : null}

      {/* Scenario Injector Bar */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-white">
              Disruption Scenario Simulator
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Inject simulated telemetry anomalies via POST /api/scenario to test AI prediction and impact propagation.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Scenario type"
              value={scenarioType}
              onChange={(e) => {
                const nextType = e.target.value as ScenarioType;
                setScenarioType(nextType);
                if (nextType === "machine_degradation") setScenarioEntity("M-A2");
                else if (nextType === "material_shortage") setScenarioEntity("MAT-POLYMER");
                else if (nextType === "workforce_shortage") setScenarioEntity("SHIFT-AFTERNOON");
                else setScenarioEntity("LINE-B");
              }}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100"
            >
              <option value="machine_degradation">Machine Degradation</option>
              <option value="material_shortage">Material Shortage</option>
              <option value="workforce_shortage">Workforce Shortage</option>
              <option value="quality_deviation">Quality Deviation</option>
            </select>
            <input
              aria-label="Target entity ID"
              value={scenarioEntity}
              onChange={(e) => setScenarioEntity(e.target.value)}
              className="w-36 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100"
              placeholder="Entity ID (e.g. M-A2)"
            />
            <label className="flex items-center gap-2 text-xs text-slate-300">
              <span>Severity: {Math.round(scenarioSeverity * 100)}%</span>
              <input
                type="range"
                min="0.2"
                max="1.0"
                step="0.05"
                value={scenarioSeverity}
                onChange={(e) => setScenarioSeverity(Number(e.target.value))}
                className="w-20"
              />
            </label>
            <button
              type="button"
              onClick={() => void handleInjectScenario()}
              disabled={actionLoading.scenario}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-50"
            >
              {actionLoading.scenario ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>Inject Scenario</span>
            </button>
          </div>
        </div>
      </section>

      {/* Alerts & Machine Health Grid */}
      <div className="grid gap-6 lg:grid-cols-2">
        {showAlerts ? (
          <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-white">
                Prioritized Disruption Alerts
              </h2>
              <span className="text-xs text-slate-400">
                {effectiveAlerts.length} total
              </span>
            </div>

            {effectiveAlerts.length === 0 ? (
              <p className="mt-4 rounded-lg border border-slate-800 bg-slate-950/60 p-4 text-xs text-slate-400">
                No active disruption alerts. All monitored lines are operating within nominal bounds.
              </p>
            ) : (
              <ul className="mt-4 space-y-3">
                {effectiveAlerts.map((alert) => {
                  const isSelected = selectedAlert?.alert_id === alert.alert_id;
                  return (
                    <li key={alert.alert_id}>
                      <button
                        type="button"
                        onClick={() => setSelectedAlertId(alert.alert_id)}
                        className={`w-full rounded-lg border p-3 text-left transition ${
                          isSelected
                            ? "border-sky-500/70 bg-sky-500/10"
                            : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-medium text-white">
                            {alert.prediction.entity_id} ·{" "}
                            {alert.prediction.disruption_type.replace("_", " ")}
                          </span>
                          <div className="flex items-center gap-1.5">
                            <StatusBadge level={alert.status} />
                            <StatusBadge level={alert.prediction.risk_level} />
                          </div>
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
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        ) : null}

        {showMachines ? (
          <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-white">
                Machine Health Telemetry Matrix
              </h2>
              <span className="text-xs text-slate-400">
                {effectiveMachines.length} machines
              </span>
            </div>

            {effectiveMachines.length === 0 ? (
              <p className="mt-4 rounded-lg border border-slate-800 bg-slate-950/60 p-4 text-xs text-slate-400">
                No machine telemetry records available.
              </p>
            ) : (
              <div className="mt-4 overflow-x-auto">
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
                    {effectiveMachines.map((machine) => (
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
            )}
          </section>
        ) : null}
      </div>

      {/* Selected Alert Decision Support Panels: Impact, What-If Simulation, AI Recommendation & Approval */}
      {selectedAlert && showAlerts ? (
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Cascading Impact */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="flex items-center gap-2">
              <GitBranch className="h-4 w-4 text-sky-400" aria-hidden="true" />
              <h2 className="text-base font-semibold text-white">Cascading Impact</h2>
            </div>
            {actionLoading.impact ? (
              <div className="mt-4 flex items-center gap-2 text-xs text-slate-400">
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                <span>Calculating dependency propagation...</span>
              </div>
            ) : impactData ? (
              <div className="mt-4 space-y-3 text-xs text-slate-300">
                <div>
                  <span className="text-slate-400">Dependency Chain:</span>
                  <p className="mt-1 font-mono text-sky-300">
                    {impactData.dependency_path.join(" → ")}
                  </p>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
                    <p className="text-slate-400">Affected Lines</p>
                    <p className="mt-0.5 font-semibold text-white">
                      {impactData.business_impact.affected_production_lines.join(", ") || "None"}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
                    <p className="text-slate-400">Affected Orders</p>
                    <p className="mt-0.5 font-semibold text-white">
                      {impactData.business_impact.affected_customer_orders.join(", ") || "None"}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
                    <p className="text-slate-400">Est. Downtime</p>
                    <p className="mt-0.5 font-semibold text-white">
                      {impactData.business_impact.estimated_downtime_hours} h
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
                    <p className="text-slate-400">Est. Financial Loss</p>
                    <p className="mt-0.5 font-semibold text-rose-300">
                      ₹{impactData.business_impact.estimated_financial_loss.toLocaleString("en-IN")}
                    </p>
                  </div>
                </div>
              </div>
            ) : (
              <p className="mt-4 text-xs text-slate-400">Select an alert to view impact.</p>
            )}
          </section>

          {/* What-If Simulation & Approval */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Sliders className="h-4 w-4 text-sky-400" aria-hidden="true" />
                <h2 className="text-base font-semibold text-white">What-If Interventions</h2>
              </div>
              <button
                type="button"
                onClick={() => void handleRunSimulation()}
                disabled={actionLoading.simulate}
                className="rounded border border-slate-700 bg-slate-800 px-2 py-1 text-xs text-slate-200 hover:bg-slate-700 disabled:opacity-50"
              >
                Re-simulate
              </button>
            </div>
            {actionLoading.simulate ? (
              <div className="mt-4 flex items-center gap-2 text-xs text-slate-400">
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                <span>Simulating preventive options...</span>
              </div>
            ) : simData && simData.interventions.length > 0 ? (
              <div className="mt-4 space-y-2.5">
                {simData.interventions.map((opt) => {
                  const isBest = simData.best_intervention_id === opt.intervention_id;
                  const isApproved = selectedAlert.status === "approved";
                  return (
                    <div
                      key={opt.intervention_id}
                      className={`rounded-lg border p-3 text-xs ${
                        isBest
                          ? "border-emerald-500/50 bg-emerald-500/5"
                          : "border-slate-800 bg-slate-950/60"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <p className="font-semibold text-white">{opt.title}</p>
                        {isBest ? (
                          <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300">
                            BEST NET SAVINGS
                          </span>
                        ) : null}
                      </div>
                      <p className="mt-1 text-slate-400">{opt.description}</p>
                      <p className="mt-2 text-slate-300">
                        Cost: ₹{opt.intervention_cost.toLocaleString("en-IN")} · Residual: ₹
                        {opt.estimated_residual_loss.toLocaleString("en-IN")} · Net Savings:{" "}
                        <span className="font-semibold text-emerald-300">
                          ₹{opt.estimated_savings.toLocaleString("en-IN")}
                        </span>
                      </p>
                      <div className="mt-2.5 flex items-center justify-between gap-2">
                        <span className="text-[11px] text-slate-400">
                          Delay: {opt.estimated_delay_minutes} min
                        </span>
                        <button
                          type="button"
                          disabled={!opt.feasible || actionLoading.approve || isApproved}
                          onClick={() => void handleApproveIntervention(opt.intervention_id)}
                          className="rounded-md bg-emerald-500 px-2.5 py-1 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          {isApproved ? "Approved" : "Approve Action"}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="mt-4 text-xs text-slate-400">No interventions simulated yet.</p>
            )}
          </section>

          {/* AI Recommendation */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-sky-400" aria-hidden="true" />
                <h2 className="text-base font-semibold text-white">AI Recommendation</h2>
              </div>
              <button
                type="button"
                onClick={() => void handleGenerateRecommendation()}
                disabled={actionLoading.recommend}
                className="rounded border border-slate-700 bg-slate-800 px-2 py-1 text-xs text-slate-200 hover:bg-slate-700 disabled:opacity-50"
              >
                Explain
              </button>
            </div>
            {actionLoading.recommend ? (
              <div className="mt-4 flex items-center gap-2 text-xs text-slate-400">
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                <span>Generating AI explanation...</span>
              </div>
            ) : recData ? (
              <div className="mt-4 space-y-3 text-xs text-slate-300">
                <p className="font-medium text-white">{recData.summary}</p>
                <div>
                  <span className="text-slate-400">Likely Root Causes:</span>
                  <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-300">
                    {recData.likely_root_causes.map((cause, idx) => (
                      <li key={idx}>{cause}</li>
                    ))}
                  </ul>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
                  <p className="text-slate-400">Decision Rationale</p>
                  <p className="mt-1 text-slate-200">{recData.reasoning}</p>
                </div>
                <p className="text-[11px] text-slate-400">
                  Owner: <span className="text-slate-200">{recData.suggested_department}</span>
                </p>
              </div>
            ) : (
              <p className="mt-4 text-xs text-slate-400">
                Click Explain to generate an AI operational recommendation.
              </p>
            )}
          </section>
        </div>
      ) : null}
    </div>
  );
}
