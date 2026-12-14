import { useMemo, useState } from "react";
import {
  ArrowRight,
  Boxes,
  ClipboardCheck,
  Cpu,
  FlaskConical,
  Loader2,
  RotateCcw,
  Users,
} from "lucide-react";
import { StatusBadge } from "../components/common/StatusBadge";
import { useCognis } from "../hooks/useCognisStore";
import type { ScenarioResponse, ScenarioType } from "../types";
import {
  formatDisruptionType,
  formatTimestamp,
  hasMachineAnomalyEvidence,
} from "../utils/formatters";

interface ScenarioCardConfig {
  type: ScenarioType;
  title: string;
  description: string;
  entityLabel: string;
  icon: typeof Cpu;
}

const SCENARIO_CARDS: ScenarioCardConfig[] = [
  {
    type: "machine_degradation",
    title: "Machine Degradation",
    description:
      "Overheats spindle temperature, elevates RMS vibration, and slows cycle time.",
    entityLabel: "Target Machine",
    icon: Cpu,
  },
  {
    type: "material_shortage",
    title: "Material Shortage",
    description:
      "Draws down inventory below safety minimum while delaying supplier ETA.",
    entityLabel: "Raw Material",
    icon: Boxes,
  },
  {
    type: "workforce_shortage",
    title: "Workforce Shortage",
    description:
      "Simulates shift absenteeism reducing available operator headcount.",
    entityLabel: "Production Shift",
    icon: Users,
  },
  {
    type: "quality_deviation",
    title: "Quality Deviation",
    description:
      "Escalates rejected unit counts above the 3.0% quality defect tolerance.",
    entityLabel: "Production Line",
    icon: ClipboardCheck,
  },
];

export function SimulationLabPage() {
  const {
    snapshot,
    machines,
    alerts,
    isMockMode,
    scenarioSubmitting,
    recommendationMap,
    triggerScenario,
    refreshAll,
    openAlertInWorkspace,
    pushToast,
  } = useCognis();

  const [entitySelections, setEntitySelections] = useState<
    Partial<Record<ScenarioType, string>>
  >({});
  const [severityMap, setSeverityMap] = useState<Record<ScenarioType, number>>({
    machine_degradation: 0.85,
    material_shortage: 0.85,
    workforce_shortage: 0.85,
    quality_deviation: 0.85,
  });
  const [submittingType, setSubmittingType] = useState<ScenarioType | null>(
    null
  );
  const [lastResult, setLastResult] = useState<ScenarioResponse | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const optionsByScenario = useMemo<
    Record<ScenarioType, Array<{ id: string; label: string }>>
  >(() => {
    const machineOpts = machines.map((m) => ({
      id: m.machine_id,
      label: `${m.machine_id} (${m.production_line_id})`,
    }));

    const inventoryOpts = (snapshot?.inventory ?? []).map((inv) => ({
      id: inv.material_id,
      label: `${inv.material_id} (${inv.production_line_id})`,
    }));

    const seenShifts = new Set<string>();
    const workforceOpts: Array<{ id: string; label: string }> = [];
    for (const w of snapshot?.workforce ?? []) {
      if (!seenShifts.has(w.shift_id)) {
        seenShifts.add(w.shift_id);
        workforceOpts.push({ id: w.shift_id, label: w.shift_id });
      }
    }

    const lineOpts = (snapshot?.production_lines ?? []).map((line) => ({
      id: line.production_line_id,
      label: `${line.production_line_id} — ${line.name}`,
    }));

    return {
      machine_degradation: machineOpts,
      material_shortage: inventoryOpts,
      workforce_shortage: workforceOpts,
      quality_deviation: lineOpts,
    };
  }, [machines, snapshot]);

  const handleInject = async (type: ScenarioType) => {
    if (scenarioSubmitting || submittingType !== null) return;
    const options = optionsByScenario[type];
    const entityId = entitySelections[type] ?? options[0]?.id ?? "";
    if (!entityId) return;

    setSubmittingType(type);
    setSubmitError(null);
    try {
      const response = await triggerScenario({
        scenario_type: type,
        entity_id: entityId,
        severity: severityMap[type],
      });
      setLastResult(response);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to inject scenario.";
      setSubmitError(message);
      setLastResult(null);
      pushToast({
        tone: "error",
        title: "Scenario Injection Failed",
        description: message,
      });
    } finally {
      setSubmittingType(null);
    }
  };

  const matchedResultAlert = useMemo(() => {
    if (!lastResult) return alerts[0] ?? null;
    return (
      lastResult.generated_alerts.find(
        (a) => a.prediction.entity_id === lastResult.entity_id
      ) ??
      lastResult.generated_alerts[0] ??
      alerts[0] ??
      null
    );
  }, [alerts, lastResult]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#10243A]">
            Simulation Lab
          </h1>
          <p className="mt-1 text-sm text-[#64748B]">
            Inject controlled manufacturing disruptions to demonstrate real-time detection and decision workflows
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <span className="rounded-full border border-[#E2E8F0] bg-white px-3 py-1 text-xs font-medium text-[#64748B]">
            {isMockMode ? "Mock Adapter" : "Live Data + AI Pipeline"} ·{" "}
            {machines.length} machines
          </span>
          <button
            type="button"
            onClick={() => {
              setLastResult(null);
              setSubmitError(null);
              void refreshAll();
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#10243A] hover:bg-slate-50"
          >
            <RotateCcw className="h-3.5 w-3.5 text-[#64748B]" aria-hidden="true" />
            <span>Sync State</span>
          </button>
        </div>
      </div>

      {submitError ? (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700"
        >
          {submitError}
        </div>
      ) : null}

      {/* Four Clean Scenario Trigger Cards */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {SCENARIO_CARDS.map(
          ({ type, title, description, entityLabel, icon: Icon }) => {
            const options = optionsByScenario[type];
            const selectedId =
              entitySelections[type] &&
              options.some((o) => o.id === entitySelections[type])
                ? (entitySelections[type] as string)
                : (options[0]?.id ?? "");
            const sev = severityMap[type];
            const isBusy = submittingType === type;

            return (
              <article
                key={type}
                className="flex flex-col justify-between rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]"
              >
                <div>
                  <span
                    className="flex h-9 w-9 items-center justify-center rounded-lg bg-teal-50 text-[#0D9488]"
                    aria-hidden="true"
                  >
                    <Icon className="h-4 w-4" />
                  </span>
                  <h2 className="mt-3.5 text-base font-semibold text-[#10243A]">
                    {title}
                  </h2>
                  <p className="mt-1 text-xs leading-relaxed text-[#64748B]">
                    {description}
                  </p>

                  <div className="mt-4 space-y-3 border-t border-[#E2E8F0] pt-4">
                    <div>
                      <label
                        htmlFor={`entity-${type}`}
                        className="block text-xs font-medium text-[#10243A]"
                      >
                        {entityLabel}
                      </label>
                      <select
                        id={`entity-${type}`}
                        value={selectedId}
                        onChange={(e) =>
                          setEntitySelections((prev) => ({
                            ...prev,
                            [type]: e.target.value,
                          }))
                        }
                        disabled={
                          options.length === 0 ||
                          submittingType !== null ||
                          scenarioSubmitting
                        }
                        className="mt-1 w-full rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5 text-xs font-medium text-[#10243A] disabled:opacity-50"
                      >
                        {options.length === 0 ? (
                          <option value="">No entities available</option>
                        ) : (
                          options.map((opt) => (
                            <option key={opt.id} value={opt.id}>
                              {opt.label}
                            </option>
                          ))
                        )}
                      </select>
                    </div>

                    <div>
                      <div className="flex items-center justify-between text-xs">
                        <label
                          htmlFor={`severity-${type}`}
                          className="font-medium text-[#10243A]"
                        >
                          Severity
                        </label>
                        <span className="font-semibold text-[#0D9488]">
                          {Math.round(sev * 100)}%
                        </span>
                      </div>
                      <input
                        id={`severity-${type}`}
                        type="range"
                        min={0.2}
                        max={1.0}
                        step={0.05}
                        value={sev}
                        onChange={(e) =>
                          setSeverityMap((prev) => ({
                            ...prev,
                            [type]: Number(e.target.value),
                          }))
                        }
                        className="mt-1.5 w-full accent-[#0D9488]"
                      />
                    </div>
                  </div>
                </div>

                <button
                  type="button"
                  disabled={
                    !selectedId || submittingType !== null || scenarioSubmitting
                  }
                  onClick={() => void handleInject(type)}
                  className="mt-4 inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#0D9488] px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-[#0F766E] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{isBusy ? "Triggering..." : "Trigger Scenario"}</span>
                </button>
              </article>
            );
          }
        )}
      </div>

      {/* Latest Simulation Result */}
      <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-[#10243A]">
              {lastResult ? "Latest Scenario Outcome" : "Current Plant Alert State"}
            </h2>
            <p className="mt-0.5 text-xs text-[#64748B]">
              {lastResult
                ? `${lastResult.message} (${lastResult.generated_alerts.length} alerts evaluated)`
                : snapshot
                  ? `Snapshot timestamp: ${formatTimestamp(snapshot.timestamp)}`
                  : "Trigger any scenario above to observe live disruption detection."}
            </p>
          </div>
          {matchedResultAlert ? (
            <button
              type="button"
              onClick={() =>
                openAlertInWorkspace(matchedResultAlert.alert_id, "overview")
              }
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#10243A] px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-[#1E3A5F]"
            >
              <span>Inspect in Workspace</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          ) : null}
        </div>

        {matchedResultAlert ? (
          <div className="mt-4 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="text-sm font-semibold text-[#10243A]">
                  {matchedResultAlert.prediction.entity_id}
                </span>
                <span className="text-xs text-[#64748B]">
                  {formatDisruptionType(
                    matchedResultAlert.prediction.disruption_type,
                    hasMachineAnomalyEvidence(matchedResultAlert.prediction)
                  )}
                </span>
              </div>
              <StatusBadge value={matchedResultAlert.prediction.risk_level} />
            </div>
            <p className="mt-2 text-xs text-[#64748B]">
              {matchedResultAlert.prediction.contributing_factors[0] ??
                "Disruption detected."}
            </p>
            {recommendationMap[matchedResultAlert.alert_id]?.loading ? (
              <p className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-[#0D9488]">
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                <span>Generating AI recommendation...</span>
              </p>
            ) : null}
          </div>
        ) : (
          <p className="mt-3 text-xs text-[#64748B]">
            No active disruption alerts currently flagged.
          </p>
        )}
      </section>
    </div>
  );
}
