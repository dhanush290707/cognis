import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  ArrowRight,
  Gauge,
  IndianRupee,
  WifiOff,
} from "lucide-react";
import { EmptyState } from "../components/common/EmptyState";
import { KpiCard } from "../components/common/KpiCard";
import {
  SkeletonCards,
  SkeletonPanel,
} from "../components/common/SkeletonLoader";
import { ActiveDisruptionFeed } from "../components/dashboard/ActiveDisruptionFeed";
import { BusinessImpactSummary } from "../components/dashboard/BusinessImpactSummary";
import { ProductionLineGrid } from "../components/dashboard/ProductionLineGrid";
import { TelemetryChartPanel } from "../components/dashboard/TelemetryChartPanel";
import { useCognis } from "../hooks/useCognisStore";
import { formatINR } from "../utils/formatters";

export function DashboardPage() {
  const {
    snapshot,
    kpis,
    machines,
    alerts,
    selectedMachineId,
    setSelectedMachineId,
    sessionHistory,
    loading,
    error,
    connectionStatus,
    decisionEnginePending,
    pendingReason,
    refreshAll,
    openAlertInWorkspace,
    setActivePage,
  } = useCognis();

  if (loading) {
    return (
      <div className="space-y-6">
        <SkeletonCards count={5} />
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-7">
            <SkeletonPanel heightClass="h-80" />
            <SkeletonPanel heightClass="h-56" />
          </div>
          <div className="space-y-6 lg:col-span-5">
            <SkeletonPanel heightClass="h-80" />
            <SkeletonPanel heightClass="h-56" />
          </div>
        </div>
      </div>
    );
  }

  if (connectionStatus === "offline" && machines.length === 0) {
    return (
      <EmptyState
        icon={<WifiOff className="h-5 w-5 text-red-600" />}
        tone="error"
        title="Backend Unreachable"
        description={
          error ??
          "Could not connect to Cognis FastAPI backend. Verify Uvicorn is running on port 8000 and retry."
        }
        action={
          <button
            type="button"
            onClick={() => void refreshAll()}
            className="rounded-lg bg-[#0D9488] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0F766E]"
          >
            Retry Connection
          </button>
        }
      />
    );
  }

  const openAlerts = alerts.filter(
    (a) => a.status === "open" || a.status === "acknowledged"
  );
  const criticalAlertsCount = openAlerts.filter(
    (a) => a.prediction.risk_level === "critical"
  ).length;

  const hasCriticalMachine = machines.some(
    (m) => m.machine_status === "critical" || m.machine_status === "down"
  );
  const hasDegradedMachine = machines.some(
    (m) => m.machine_status === "degraded"
  );

  const plantStatus =
    criticalAlertsCount > 0 || hasCriticalMachine
      ? { label: "Critical", accent: "red" as const, sub: "Immediate attention needed" }
      : openAlerts.length > 0 || hasDegradedMachine
        ? { label: "Warning", accent: "amber" as const, sub: "Active early warnings" }
        : { label: "Healthy", accent: "emerald" as const, sub: "Operating normally" };

  const lines = snapshot?.production_lines ?? [];
  const totalTarget = lines.reduce((acc, l) => acc + l.target_units_per_hour, 0);
  const totalActual = lines.reduce((acc, l) => acc + l.actual_units_per_hour, 0);
  const perfPercent =
    kpis?.overall_oee_percent ??
    (totalTarget > 0 ? Math.round((totalActual / totalTarget) * 1000) / 10 : null);

  const singleAlertExposures = openAlerts.map(
    (a) =>
      a.business_impact.expected_financial_loss ??
      a.business_impact.estimated_financial_loss
  );
  const maxSingleExposure =
    singleAlertExposures.length > 0 ? Math.max(...singleAlertExposures) : null;

  const topPriorityAlert = openAlerts[0] ?? alerts[0] ?? null;
  const topRecommendation =
    topPriorityAlert?.recommendation ?? null;

  return (
    <div className="space-y-6">
      {/* Page Heading & Next Action Banner */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#10243A]">
            Operations Overview
          </h1>
          <p className="mt-1 text-sm text-[#64748B]">
            Executive summary of plant health, prioritized disruptions, and recommended actions
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {topPriorityAlert ? (
            <button
              type="button"
              onClick={() =>
                openAlertInWorkspace(topPriorityAlert.alert_id, "overview")
              }
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#0D9488] px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-[#0F766E]"
            >
              <span>
                Inspect Top Alert ({topPriorityAlert.prediction.entity_id})
              </span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setActivePage("simulation")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3.5 py-2 text-xs font-semibold text-[#10243A] transition hover:bg-slate-50"
            >
              <span>Run Scenario in Simulation Lab</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      {decisionEnginePending ? (
        <div
          role="status"
          className="rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-900"
        >
          <span className="font-semibold">Decision Engine Pending Integration:</span>{" "}
          {pendingReason ??
            "Live plant telemetry and AI predictions are active; financial impact and interventions remain unavailable until Decision Engine is merged."}
        </div>
      ) : null}

      {/* Compact Executive KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <KpiCard
          title="Plant Status"
          value={plantStatus.label}
          subtitle={plantStatus.sub}
          accent={plantStatus.accent}
          icon={<Activity className="h-4 w-4" />}
        />
        <KpiCard
          title="Active Disruptions"
          value={
            decisionEnginePending && !snapshot
              ? "Pending"
              : String(openAlerts.length)
          }
          subtitle="Open or acknowledged alerts"
          accent={openAlerts.length > 0 ? "amber" : "neutral"}
          icon={<AlertTriangle className="h-4 w-4" />}
        />
        <KpiCard
          title="Critical Alerts"
          value={
            decisionEnginePending && !snapshot
              ? "Pending"
              : String(criticalAlertsCount)
          }
          subtitle="High-urgency disruptions"
          accent={criticalAlertsCount > 0 ? "red" : "neutral"}
          icon={<AlertOctagon className="h-4 w-4" />}
        />
        <KpiCard
          title="Production Output"
          value={perfPercent !== null ? `${perfPercent.toFixed(1)}%` : "Unavailable"}
          subtitle={
            totalTarget > 0
              ? `${totalActual.toFixed(0)} / ${totalTarget.toFixed(0)} units/hr`
              : "Awaiting snapshot"
          }
          accent="cyan"
          icon={<Gauge className="h-4 w-4" />}
        />
        <KpiCard
          title="Peak Alert Exposure"
          value={
            decisionEnginePending
              ? "Pending"
              : maxSingleExposure !== null
                ? formatINR(maxSingleExposure)
                : formatINR(0)
          }
          subtitle="Highest single-alert exposure"
          accent={maxSingleExposure && maxSingleExposure > 0 ? "amber" : "neutral"}
          icon={<IndianRupee className="h-4 w-4" />}
        />
      </div>

      {/* Asymmetric Two-Column Executive Layout */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left Column (7/12): Performance Chart + Line Health */}
        <div className="space-y-6 lg:col-span-7">
          <TelemetryChartPanel
            machines={machines}
            selectedMachineId={selectedMachineId}
            onSelectMachine={setSelectedMachineId}
            sessionHistory={sessionHistory}
          />
          <ProductionLineGrid
            lines={lines}
            machines={machines}
            alerts={alerts}
          />
        </div>

        {/* Right Column (5/12): Prioritized Disruptions + Next Action / Impact */}
        <div className="space-y-6 lg:col-span-5">
          <ActiveDisruptionFeed
            alerts={openAlerts.length > 0 ? openAlerts : alerts}
            decisionEnginePending={decisionEnginePending}
            onViewAnalysis={(alertId) =>
              openAlertInWorkspace(alertId, "overview")
            }
          />

          {topRecommendation && topPriorityAlert ? (
            <section className="rounded-xl border border-teal-200 bg-teal-50/50 p-5">
              <p className="text-xs font-semibold text-[#0F766E]">
                Recommended Next Step · {topPriorityAlert.prediction.entity_id}
              </p>
              <p className="mt-1.5 text-sm font-medium text-[#10243A]">
                {topRecommendation.summary}
              </p>
              <div className="mt-3 flex items-center justify-between gap-2 text-xs text-[#64748B]">
                <span>Team: {topRecommendation.suggested_department}</span>
                <button
                  type="button"
                  onClick={() =>
                    openAlertInWorkspace(
                      topPriorityAlert.alert_id,
                      "interventions"
                    )
                  }
                  className="inline-flex items-center gap-1 font-semibold text-[#0D9488] hover:text-[#0F766E]"
                >
                  <span>Review &amp; Approve</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </section>
          ) : null}

          <BusinessImpactSummary
            alerts={alerts}
            decisionEnginePending={decisionEnginePending}
            onOpenDecisionCenter={(alertId) =>
              openAlertInWorkspace(alertId, "interventions")
            }
          />
        </div>
      </div>
    </div>
  );
}
