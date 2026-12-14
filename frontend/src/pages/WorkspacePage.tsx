import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import {
  AlertTriangle,
  BrainCircuit,
  CheckCircle2,
  Search,
  Star,
} from "lucide-react";
import { ConfirmDialog } from "../components/common/ConfirmDialog";
import { EmptyState } from "../components/common/EmptyState";
import { SkeletonPanel } from "../components/common/SkeletonLoader";
import { StatusBadge } from "../components/common/StatusBadge";
import { CascadingImpactGraph } from "../components/decisions/CascadingImpactGraph";
import { InterventionComparisonTable } from "../components/decisions/InterventionComparisonTable";
import { RecommendationPanel } from "../components/decisions/RecommendationPanel";
import { useCognis } from "../hooks/useCognisStore";
import type {
  AlertStatus,
  DisruptionType,
  Intervention,
  RiskLevel,
  WorkspaceTabId,
} from "../types";
import {
  canApproveIntervention,
  formatDisruptionType,
  formatINR,
  formatTimestamp,
  getAlertLines,
  hasMachineAnomalyEvidence,
  isIsolationForestRawScore,
} from "../utils/formatters";

type CategoryFilter = "all" | DisruptionType | "machine_anomaly";

const SEVERITY_BORDER: Record<RiskLevel, string> = {
  critical: "border-l-red-500",
  high: "border-l-amber-500",
  medium: "border-l-[#0D9488]",
  low: "border-l-slate-300",
};

const WORKSPACE_TABS: Array<{ id: WorkspaceTabId; label: string }> = [
  { id: "overview", label: "Overview" },
  { id: "evidence", label: "Evidence" },
  { id: "interventions", label: "Interventions" },
];

export function WorkspacePage() {
  const {
    snapshot,
    alerts,
    selectedAlertId,
    setSelectedAlertId,
    workspaceTab,
    setWorkspaceTab,
    dataSource,
    impactCache,
    simulationCache,
    recommendationMap,
    decisionLoadingMap,
    decisionEnginePending,
    health,
    loadDecisionDetails,
    requestRecommendation,
    approveSelectedIntervention,
    pushToast,
  } = useCognis();

  const [searchQuery, setSearchQuery] = useState<string>("");
  const [severityFilter, setSeverityFilter] = useState<"all" | RiskLevel>("all");
  const [categoryFilter, setCategoryFilter] = useState<CategoryFilter>("all");
  const [statusFilter, setStatusFilter] = useState<"all" | AlertStatus>("all");

  const [pendingApproval, setPendingApproval] = useState<Intervention | null>(
    null
  );
  const [approving, setApproving] = useState<boolean>(false);
  const autoRequestedRecsRef = useRef<Set<string>>(new Set());

  const isPartialLivePending =
    dataSource === "live_data_and_ai_decision_pending";

  const filteredAlerts = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return alerts.filter((alert) => {
      const pred = alert.prediction;
      if (severityFilter !== "all" && pred.risk_level !== severityFilter) {
        return false;
      }
      if (statusFilter !== "all" && alert.status !== statusFilter) {
        return false;
      }
      if (categoryFilter === "machine_anomaly") {
        if (!hasMachineAnomalyEvidence(pred)) return false;
      } else if (
        categoryFilter !== "all" &&
        pred.disruption_type !== categoryFilter
      ) {
        return false;
      }
      if (q) {
        const hay = [
          pred.entity_id,
          alert.alert_id,
          formatDisruptionType(pred.disruption_type, hasMachineAnomalyEvidence(pred)),
          ...pred.contributing_factors,
          ...getAlertLines(alert, snapshot),
        ]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [alerts, categoryFilter, searchQuery, severityFilter, snapshot, statusFilter]);

  const activeAlert =
    filteredAlerts.find((a) => a.alert_id === selectedAlertId) ??
    alerts.find((a) => a.alert_id === selectedAlertId) ??
    filteredAlerts[0] ??
    null;

  const activeRecEntry = activeAlert
    ? recommendationMap[activeAlert.alert_id]
    : undefined;

  useEffect(() => {
    if (!activeAlert || decisionEnginePending) return;
    if (
      !impactCache[activeAlert.alert_id] &&
      !decisionLoadingMap[activeAlert.alert_id]
    ) {
      void loadDecisionDetails(activeAlert.alert_id);
    }
  }, [
    activeAlert,
    decisionEnginePending,
    decisionLoadingMap,
    impactCache,
    loadDecisionDetails,
  ]);

  useEffect(() => {
    if (!activeAlert || decisionEnginePending) return;
    if (
      !activeAlert.recommendation &&
      !activeRecEntry?.data &&
      !activeRecEntry?.loading &&
      !activeRecEntry?.error &&
      !autoRequestedRecsRef.current.has(activeAlert.alert_id)
    ) {
      autoRequestedRecsRef.current.add(activeAlert.alert_id);
      void requestRecommendation(activeAlert.alert_id);
    }
  }, [
    activeAlert,
    activeRecEntry,
    decisionEnginePending,
    requestRecommendation,
  ]);

  const handleTabKeyDown = (
    e: KeyboardEvent<HTMLButtonElement>,
    idx: number
  ) => {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      setWorkspaceTab(WORKSPACE_TABS[(idx + 1) % WORKSPACE_TABS.length].id);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      setWorkspaceTab(
        WORKSPACE_TABS[(idx - 1 + WORKSPACE_TABS.length) % WORKSPACE_TABS.length]
          .id
      );
    }
  };

  const impactResponse = activeAlert
    ? impactCache[activeAlert.alert_id]
    : undefined;
  const simResponse = activeAlert
    ? simulationCache[activeAlert.alert_id]
    : undefined;
  const loadingDetails = activeAlert
    ? decisionLoadingMap[activeAlert.alert_id] ?? false
    : false;
  const recEntry = activeAlert
    ? recommendationMap[activeAlert.alert_id]
    : undefined;

  const impact = impactResponse?.business_impact ?? activeAlert?.business_impact;
  const interventions =
    simResponse?.interventions ?? activeAlert?.interventions ?? [];
  const recommendedId =
    recEntry?.data?.recommended_intervention_id ??
    simResponse?.best_intervention_id ??
    null;

  const recommendedOption =
    interventions.find(
      (item) =>
        item.intervention_id === recommendedId && canApproveIntervention(item)
    ) ??
    interventions.find((item) => canApproveIntervention(item)) ??
    null;

  const baselineLoss =
    simResponse?.baseline_expected_loss_inr ??
    impact?.expected_financial_loss ??
    impact?.estimated_financial_loss ??
    0;

  const handleConfirmApproval = async () => {
    if (!activeAlert || !pendingApproval || !canApproveIntervention(pendingApproval))
      return;
    setApproving(true);
    try {
      await approveSelectedIntervention(activeAlert.alert_id, {
        intervention_id: pendingApproval.intervention_id,
        approved_by: "Plant Operations Lead",
        notes: "Approved from Cognis Workspace (simulated workflow).",
      });
      setPendingApproval(null);
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Approval Rejected",
        description:
          err instanceof Error ? err.message : "Failed to approve intervention.",
      });
    } finally {
      setApproving(false);
    }
  };

  const matchingMachine = activeAlert
    ? snapshot?.machine_readings.find(
        (m) => m.machine_id === activeAlert.prediction.entity_id
      )
    : undefined;
  const matchingInv = activeAlert
    ? snapshot?.inventory.find(
        (i) => i.material_id === activeAlert.prediction.entity_id
      )
    : undefined;
  const matchingWorkforce = activeAlert
    ? snapshot?.workforce.find(
        (w) => w.shift_id === activeAlert.prediction.entity_id
      )
    : undefined;
  const matchingQuality = activeAlert
    ? snapshot?.quality.find(
        (q) => q.production_line_id === activeAlert.prediction.entity_id
      )
    : undefined;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#10243A]">
          Disruption &amp; Decision Workspace
        </h1>
        <p className="mt-1 text-sm text-[#64748B]">
          Triage active early warnings, inspect model evidence, compare interventions, and approve mitigations
        </p>
      </div>

      {/* Master-Detail Two-Column Split */}
      <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
        {/* Left Panel: Compact Disruption Queue */}
        <aside
          aria-label="Disruption queue"
          className="space-y-3 rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-[0_1px_2px_rgba(16,36,58,0.04)] lg:col-span-4"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-[#10243A]">
              Disruption Queue
            </h2>
            <span className="text-xs text-[#64748B]">
              {filteredAlerts.length} of {alerts.length}
            </span>
          </div>

          {/* Search */}
          <div className="relative">
            <Search
              className="pointer-events-none absolute top-2.5 left-3 h-3.5 w-3.5 text-[#64748B]"
              aria-hidden="true"
            />
            <label htmlFor="workspace-search" className="visually-hidden">
              Search alerts
            </label>
            <input
              id="workspace-search"
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search machine, material, factor..."
              className="w-full rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] py-1.5 pr-3 pl-8 text-xs text-[#10243A] placeholder:text-[#94A3B8]"
            />
          </div>

          {/* Compact Filters */}
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label htmlFor="ws-severity" className="visually-hidden">
                Filter severity
              </label>
              <select
                id="ws-severity"
                value={severityFilter}
                onChange={(e) =>
                  setSeverityFilter(e.target.value as "all" | RiskLevel)
                }
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-2 py-1.5 text-xs text-[#10243A]"
              >
                <option value="all">Severity</option>
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>

            <div>
              <label htmlFor="ws-category" className="visually-hidden">
                Filter category
              </label>
              <select
                id="ws-category"
                value={categoryFilter}
                onChange={(e) =>
                  setCategoryFilter(e.target.value as CategoryFilter)
                }
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-2 py-1.5 text-xs text-[#10243A]"
              >
                <option value="all">Category</option>
                <option value="machine_failure">Machine Failure</option>
                <option value="machine_anomaly">Machine Anomaly</option>
                <option value="material_shortage">Material</option>
                <option value="workforce_shortage">Workforce</option>
                <option value="quality_deviation">Quality</option>
              </select>
            </div>

            <div>
              <label htmlFor="ws-status" className="visually-hidden">
                Filter status
              </label>
              <select
                id="ws-status"
                value={statusFilter}
                onChange={(e) =>
                  setStatusFilter(e.target.value as "all" | AlertStatus)
                }
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-2 py-1.5 text-xs text-[#10243A]"
              >
                <option value="all">Status</option>
                <option value="open">Open</option>
                <option value="acknowledged">Acknowledged</option>
                <option value="approved">Approved</option>
                <option value="resolved">Resolved</option>
                <option value="dismissed">Dismissed</option>
              </select>
            </div>
          </div>

          {/* Clickable Queue Cards */}
          {filteredAlerts.length === 0 ? (
            <div className="rounded-lg border border-dashed border-[#E2E8F0] bg-[#F8FAFC] p-5 text-center text-xs text-[#64748B]">
              {decisionEnginePending && alerts.length === 0
                ? "Alerts pending Decision Engine integration."
                : "No disruptions match current filters."}
            </div>
          ) : (
            <ul className="space-y-2">
              {filteredAlerts.map((alert) => {
                const pred = alert.prediction;
                const isSelected = alert.alert_id === activeAlert?.alert_id;
                const category = formatDisruptionType(
                  pred.disruption_type,
                  hasMachineAnomalyEvidence(pred)
                );
                const borderColor = SEVERITY_BORDER[pred.risk_level];
                const lossLabel =
                  isPartialLivePending &&
                  alert.business_impact.estimated_financial_loss === 0
                    ? "Impact pending"
                    : formatINR(alert.business_impact.estimated_financial_loss);

                return (
                  <li key={alert.alert_id}>
                    <button
                      type="button"
                      onClick={() => setSelectedAlertId(alert.alert_id)}
                      aria-current={isSelected ? "true" : undefined}
                      className={`w-full rounded-lg border border-l-[3px] ${borderColor} p-3 text-left transition ${
                        isSelected
                          ? "border-[#0D9488] bg-teal-50/40 shadow-[0_1px_2px_rgba(13,148,136,0.12)]"
                          : "border-[#E2E8F0] bg-white hover:bg-[#F8FAFC]"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-[#10243A]">
                            {pred.entity_id}
                          </p>
                          <p className="truncate text-xs text-[#64748B]">
                            {category}
                          </p>
                        </div>
                        <StatusBadge value={pred.risk_level} />
                      </div>

                      <div className="mt-2.5 flex items-center justify-between gap-2 text-xs">
                        <span className="font-medium text-[#10243A]">
                          {lossLabel}
                        </span>
                        <StatusBadge value={alert.status} />
                      </div>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </aside>

        {/* Right Panel: Master Alert Detail & Decision Workflow */}
        <section className="space-y-5 lg:col-span-8">
          {!activeAlert || !impact ? (
            <EmptyState
              icon={<AlertTriangle className="h-5 w-5" />}
              tone={decisionEnginePending ? "warning" : "neutral"}
              title={
                decisionEnginePending
                  ? "Workspace Waiting for Alerts"
                  : "No Disruption Selected"
              }
              description={
                decisionEnginePending
                  ? "Live Decision Engine alert assembly is pending integration, or no active disruptions match filters."
                  : "Select an alert from the left queue or inject a disruption scenario in Simulation Lab."
              }
            />
          ) : (
            <>
              {/* Alert Header + Prominent Recommended Action + Impact KPI Row */}
              <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge value={activeAlert.prediction.risk_level} />
                      <StatusBadge value={activeAlert.status} />
                      <span className="text-xs text-[#64748B]">
                        Horizon: {activeAlert.prediction.prediction_window_minutes} min ·{" "}
                        {formatTimestamp(activeAlert.prediction.timestamp)}
                      </span>
                    </div>
                    <h2 className="mt-2 text-xl font-semibold text-[#10243A]">
                      {activeAlert.prediction.entity_id} ·{" "}
                      {formatDisruptionType(
                        activeAlert.prediction.disruption_type,
                        hasMachineAnomalyEvidence(activeAlert.prediction)
                      )}
                    </h2>
                    <p className="mt-1 text-sm text-[#64748B]">
                      {recEntry?.data?.summary ??
                        activeAlert.prediction.contributing_factors[0] ??
                        "Telemetry deviation detected for operational review."}
                    </p>
                  </div>

                  {!decisionEnginePending ? (
                    <button
                      type="button"
                      onClick={() => void loadDecisionDetails(activeAlert.alert_id)}
                      disabled={loadingDetails}
                      className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#10243A] hover:bg-slate-50 disabled:opacity-50"
                    >
                      {loadingDetails ? "Syncing..." : "Refresh Analysis"}
                    </button>
                  ) : null}
                </div>

                {/* Prominent Recommended Action Strip */}
                {recommendedOption ? (
                  <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-teal-200 bg-teal-50/50 px-4 py-3">
                    <div className="flex items-start gap-2.5">
                      <Star
                        className="mt-0.5 h-4 w-4 shrink-0 text-[#0D9488]"
                        aria-hidden="true"
                      />
                      <div>
                        <p className="text-xs font-semibold text-[#0F766E]">
                          Recommended Action · {recommendedOption.title}
                        </p>
                        <p className="text-xs text-[#64748B]">
                          Cost {formatINR(recommendedOption.intervention_cost)} · Net Savings{" "}
                          <strong className="text-emerald-700">
                            {formatINR(recommendedOption.estimated_savings)}
                          </strong>{" "}
                          · Delay {recommendedOption.estimated_delay_minutes} min
                        </p>
                      </div>
                    </div>

                    {activeAlert.status !== "approved" ? (
                      <button
                        type="button"
                        onClick={() => setPendingApproval(recommendedOption)}
                        className="rounded-lg bg-[#0D9488] px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-[#0F766E]"
                      >
                        Approve Recommended
                      </button>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700">
                        <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                        Approved (Simulated)
                      </span>
                    )}
                  </div>
                ) : null}

                {/* Compact Business Impact KPI Row */}
                <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-[#E2E8F0] pt-4 sm:grid-cols-3 lg:grid-cols-6">
                  <div>
                    <dt className="text-xs text-[#64748B]">Affected Lines</dt>
                    <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                      {impact.affected_production_lines.join(", ") ||
                        (decisionEnginePending && !impactResponse
                          ? "Pending"
                          : "None")}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-[#64748B]">Affected Orders</dt>
                    <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                      {impact.affected_customer_orders.join(", ") ||
                        (decisionEnginePending && !impactResponse
                          ? "Pending"
                          : "None")}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-[#64748B]">Est. Downtime</dt>
                    <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                      {decisionEnginePending &&
                      !impactResponse &&
                      impact.estimated_downtime_hours === 0
                        ? "Pending"
                        : `${impact.estimated_downtime_hours.toFixed(1)} h`}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-[#64748B]">Units Lost</dt>
                    <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                      {decisionEnginePending &&
                      !impactResponse &&
                      impact.estimated_units_lost === 0
                        ? "Pending"
                        : Math.round(impact.estimated_units_lost)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-[#64748B]">Unmitigated Loss</dt>
                    <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                      {decisionEnginePending &&
                      !impactResponse &&
                      impact.estimated_financial_loss === 0
                        ? "Pending"
                        : formatINR(impact.estimated_financial_loss)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-[#64748B]">Expected Loss</dt>
                    <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                      {impact.expected_financial_loss !== null
                        ? formatINR(impact.expected_financial_loss)
                        : decisionEnginePending && !impactResponse
                          ? "Pending"
                          : "N/A (Deterministic)"}
                    </dd>
                  </div>
                </dl>
              </div>

              {/* Workspace Detail Tabs */}
              <div className="border-b border-[#E2E8F0]">
                <div
                  role="tablist"
                  aria-label="Workspace detail views"
                  className="flex gap-2"
                >
                  {WORKSPACE_TABS.map(({ id, label }, idx) => {
                    const selected = workspaceTab === id;
                    return (
                      <button
                        key={id}
                        id={`ws-tab-${id}`}
                        type="button"
                        role="tab"
                        aria-selected={selected}
                        tabIndex={selected ? 0 : -1}
                        onClick={() => setWorkspaceTab(id)}
                        onKeyDown={(e) => handleTabKeyDown(e, idx)}
                        className={`px-4 py-2.5 text-xs font-semibold transition ${
                          selected
                            ? "text-[#10243A]"
                            : "text-[#64748B] hover:text-[#10243A]"
                        }`}
                      >
                        {label}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* TAB 1: Overview */}
              <div
                role="tabpanel"
                aria-labelledby="ws-tab-overview"
                hidden={workspaceTab !== "overview"}
                className="space-y-5"
              >
                <CascadingImpactGraph
                  rootEntityId={activeAlert.prediction.entity_id}
                  impact={impact}
                  dependencyPath={impactResponse?.dependency_path}
                  decisionEnginePending={decisionEnginePending && !impactResponse}
                />

                <RecommendationPanel
                  entry={recEntry}
                  nvidiaConfigured={Boolean(health?.nvidia_configured)}
                  disabled={decisionEnginePending}
                  onGenerate={() =>
                    void requestRecommendation(activeAlert.alert_id)
                  }
                />

                <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
                  <h3 className="text-sm font-semibold text-[#10243A]">
                    Key Contributing Factors
                  </h3>
                  {activeAlert.prediction.contributing_factors.length === 0 ? (
                    <p className="mt-2 text-xs text-[#64748B]">
                      No contributing factors reported.
                    </p>
                  ) : (
                    <ul className="mt-3 space-y-1.5 text-xs text-[#64748B]">
                      {activeAlert.prediction.contributing_factors.map((f, i) => (
                        <li key={i} className="flex items-start gap-2">
                          <span
                            className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[#0D9488]"
                            aria-hidden="true"
                          />
                          <span className="text-[#10243A]">{f}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              </div>

              {/* TAB 2: Evidence (AI Transparency & Telemetry) */}
              <div
                role="tabpanel"
                aria-labelledby="ws-tab-evidence"
                hidden={workspaceTab !== "evidence"}
                className="space-y-5"
              >
                <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
                  <div className="flex items-center gap-2">
                    <BrainCircuit
                      className="h-4 w-4 text-[#0D9488]"
                      aria-hidden="true"
                    />
                    <h3 className="text-sm font-semibold text-[#10243A]">
                      AI &amp; Rule Transparency
                    </h3>
                  </div>

                  <div className="mt-4 grid gap-4 md:grid-cols-2">
                    <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4">
                      <p className="text-xs font-medium text-[#64748B]">
                        {activeAlert.prediction.disruption_type ===
                        "machine_failure"
                          ? "Random Forest Failure Estimate"
                          : "Deterministic Operational Assessment"}
                      </p>
                      <p className="mt-1.5 text-lg font-semibold text-[#10243A]">
                        {activeAlert.prediction.probability !== null
                          ? `${(activeAlert.prediction.probability * 100).toFixed(1)}%`
                          : "Deterministic Rule"}
                      </p>
                      <p className="mt-1 text-xs text-[#64748B]">
                        {activeAlert.prediction.probability !== null
                          ? "Uncalibrated synthetic-model estimate over a 60-minute horizon, not a calibrated real-world probability."
                          : "Derived directly from inventory stockout runway, staffing ratio, or defect threshold exceedance."}
                      </p>
                    </div>

                    <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4">
                      <p className="text-xs font-medium text-[#64748B]">
                        Isolation Forest Raw Anomaly Score
                      </p>
                      <p className="mt-1.5 text-lg font-semibold text-[#10243A]">
                        {activeAlert.prediction.anomaly_score !== null
                          ? activeAlert.prediction.anomaly_score.toFixed(4)
                          : "Not Applicable"}
                      </p>
                      <p className="mt-1 text-xs text-[#64748B]">
                        {activeAlert.prediction.anomaly_score !== null
                          ? isIsolationForestRawScore(activeAlert.prediction)
                            ? "Raw decision_function score (negative indicates multivariate outlier; never a failure percentage)."
                            : "Raw adapter anomaly indicator (not a calibrated failure probability)."
                          : "Multivariate anomaly scoring applies to machine sensor readings only."}
                      </p>
                    </div>
                  </div>
                </section>

                {/* Observed Snapshot Telemetry */}
                <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
                  <h3 className="text-sm font-semibold text-[#10243A]">
                    Observed Operational Telemetry
                  </h3>

                  {matchingMachine ? (
                    <dl className="mt-4 grid grid-cols-2 gap-4 text-xs sm:grid-cols-3">
                      <div>
                        <dt className="text-[#64748B]">Temperature</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingMachine.temperature_c.toFixed(1)} °C
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">RMS Vibration</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingMachine.vibration_mm_s.toFixed(2)} mm/s
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Cycle Time</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingMachine.cycle_time_seconds.toFixed(2)} s
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Since Maintenance</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingMachine.hours_since_maintenance.toFixed(1)} h
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Operating Hours</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingMachine.operating_hours.toFixed(1)} h
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Machine Status</dt>
                        <dd className="mt-1">
                          <StatusBadge value={matchingMachine.machine_status} />
                        </dd>
                      </div>
                    </dl>
                  ) : matchingInv ? (
                    <dl className="mt-4 grid grid-cols-2 gap-4 text-xs sm:grid-cols-4">
                      <div>
                        <dt className="text-[#64748B]">Available Qty</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingInv.available_quantity.toFixed(1)} units
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Consumption</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingInv.hourly_consumption.toFixed(1)} /hr
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Safety Minimum</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingInv.minimum_stock_level.toFixed(1)} units
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Replenishment ETA</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingInv.replenishment_eta_hours.toFixed(1)} h
                        </dd>
                      </div>
                    </dl>
                  ) : matchingWorkforce ? (
                    <dl className="mt-4 grid grid-cols-3 gap-4 text-xs">
                      <div>
                        <dt className="text-[#64748B]">Line</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingWorkforce.production_line_id}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Available</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingWorkforce.available_workers} workers
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Required</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingWorkforce.required_workers} workers
                        </dd>
                      </div>
                    </dl>
                  ) : matchingQuality ? (
                    <dl className="mt-4 grid grid-cols-3 gap-4 text-xs">
                      <div>
                        <dt className="text-[#64748B]">Inspected</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingQuality.inspected_units} units
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Rejected</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-[#10243A]">
                          {matchingQuality.rejected_units} units
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[#64748B]">Defect Rate</dt>
                        <dd className="mt-0.5 text-sm font-semibold text-red-700">
                          {(matchingQuality.defect_rate * 100).toFixed(2)}%
                        </dd>
                      </div>
                    </dl>
                  ) : (
                    <p className="mt-3 text-xs text-[#64748B]">
                      No direct snapshot record matched for {activeAlert.prediction.entity_id}.
                    </p>
                  )}
                </section>
              </div>

              {/* TAB 3: Interventions & Approval */}
              <div
                role="tabpanel"
                aria-labelledby="ws-tab-interventions"
                hidden={workspaceTab !== "interventions"}
                className="space-y-5"
              >
                {loadingDetails && interventions.length === 0 ? (
                  <SkeletonPanel heightClass="h-64" />
                ) : (
                  <InterventionComparisonTable
                    interventions={interventions}
                    baselineLossInr={baselineLoss}
                    recommendedInterventionId={recommendedId}
                    alertStatus={activeAlert.status}
                    onRequestApprove={(item) => setPendingApproval(item)}
                  />
                )}

                <RecommendationPanel
                  entry={recEntry}
                  nvidiaConfigured={Boolean(health?.nvidia_configured)}
                  disabled={decisionEnginePending}
                  onGenerate={() =>
                    void requestRecommendation(activeAlert.alert_id)
                  }
                />
              </div>

              {/* Sticky Approval Bar when an actionable intervention exists */}
              {recommendedOption ? (
                <div className="sticky bottom-3 z-20 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E2E8F0] bg-white px-5 py-3.5 shadow-lg">
                  <div className="text-xs">
                    <p className="font-semibold text-[#10243A]">
                      {activeAlert.status === "approved"
                        ? `Simulated Approval Recorded · ${activeAlert.prediction.entity_id}`
                        : `Ready to Approve · ${recommendedOption.title}`}
                    </p>
                    <p className="text-[#64748B]">
                      Estimated savings{" "}
                      <strong className="text-emerald-700">
                        {formatINR(recommendedOption.estimated_savings)}
                      </strong>{" "}
                      · Simulated approval updates SQLite &amp; application state only
                    </p>
                  </div>

                  {activeAlert.status !== "approved" ? (
                    <button
                      type="button"
                      onClick={() => setPendingApproval(recommendedOption)}
                      className="rounded-lg bg-[#0D9488] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#0F766E]"
                    >
                      Approve Mitigation
                    </button>
                  ) : (
                    <StatusBadge value="approved" />
                  )}
                </div>
              ) : null}
            </>
          )}
        </section>
      </div>

      {/* Native Confirmation Modal */}
      <ConfirmDialog
        open={pendingApproval !== null && activeAlert !== null}
        title="Confirm Simulated Intervention Approval"
        description={
          pendingApproval && activeAlert
            ? `Approve '${pendingApproval.title}' (${pendingApproval.intervention_id}) for ${activeAlert.prediction.entity_id}?`
            : ""
        }
        details={
          pendingApproval && activeAlert
            ? [
                `Alert ID: ${activeAlert.alert_id}`,
                `Action Cost: ${formatINR(pendingApproval.intervention_cost)}`,
                `Estimated Total Cost: ${formatINR(pendingApproval.estimated_total_cost)}`,
                `Estimated Net Savings: ${formatINR(pendingApproval.estimated_savings)}`,
                `Schedule Delay: ${pendingApproval.estimated_delay_minutes} min`,
              ]
            : []
        }
        confirmLabel="Confirm Approval"
        busy={approving}
        onConfirm={() => void handleConfirmApproval()}
        onCancel={() => {
          if (!approving) setPendingApproval(null);
        }}
      />
    </div>
  );
}
