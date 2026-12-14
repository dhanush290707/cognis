import type {
  DisruptionAlert,
  DisruptionType,
  Intervention,
  PlantSnapshot,
  PredictionResult,
  RecommendationProvenance,
  RiskLevel,
} from "../types";

const INR_FORMATTER = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

const NUMBER_FORMATTER = new Intl.NumberFormat("en-IN");

export const HUMAN_REVIEW_INTERVENTION_ID = "HUMAN_REVIEW_REQUIRED";

export function formatINR(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "Unavailable";
  }
  return INR_FORMATTER.format(value);
}

export function formatNumber(
  value: number | null | undefined,
  decimals = 0
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  if (decimals > 0) {
    return value.toFixed(decimals);
  }
  return NUMBER_FORMATTER.format(Math.round(value));
}

export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

export function formatShortTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleTimeString("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

export function formatDisruptionType(
  type: DisruptionType,
  hasNegativeAnomaly?: boolean
): string {
  if (type === "machine_failure" && hasNegativeAnomaly) {
    return "Machine Failure / Anomaly";
  }
  switch (type) {
    case "machine_failure":
      return "Machine Failure";
    case "material_shortage":
      return "Material Shortage";
    case "workforce_shortage":
      return "Workforce Shortage";
    case "quality_deviation":
      return "Quality Deviation";
  }
}

export const RISK_ORDER: Record<RiskLevel, number> = {
  critical: 3,
  high: 2,
  medium: 1,
  low: 0,
};

export function sortAlertsBySeverity(
  alerts: DisruptionAlert[]
): DisruptionAlert[] {
  return [...alerts].sort((a, b) => {
    const aOpen = a.status === "open" || a.status === "acknowledged" ? 1 : 0;
    const bOpen = b.status === "open" || b.status === "acknowledged" ? 1 : 0;
    if (aOpen !== bOpen) return bOpen - aOpen;

    const riskDiff =
      RISK_ORDER[b.prediction.risk_level] - RISK_ORDER[a.prediction.risk_level];
    if (riskDiff !== 0) return riskDiff;

    const aExposure =
      a.business_impact.expected_financial_loss ??
      a.business_impact.estimated_financial_loss;
    const bExposure =
      b.business_impact.expected_financial_loss ??
      b.business_impact.estimated_financial_loss;
    if (aExposure !== bExposure) return bExposure - aExposure;

    const aProb = a.prediction.probability ?? -1;
    const bProb = b.prediction.probability ?? -1;
    if (aProb !== bProb) return bProb - aProb;

    return b.created_at.localeCompare(a.created_at);
  });
}

export function canApproveIntervention(
  intervention: Intervention | null | undefined
): boolean {
  if (!intervention) return false;
  const id = intervention.intervention_id.trim();
  if (!id || id === HUMAN_REVIEW_INTERVENTION_ID) return false;
  return intervention.feasible;
}

export function isIsolationForestRawScore(pred: PredictionResult): boolean {
  if (pred.anomaly_score === null) return false;
  return (
    pred.anomaly_score < 0 ||
    pred.contributing_factors.some((f) =>
      f.toLowerCase().includes("isolation forest")
    )
  );
}

export function hasMachineAnomalyEvidence(pred: PredictionResult): boolean {
  if (pred.anomaly_score === null) return false;
  return pred.anomaly_score < 0 || isIsolationForestRawScore(pred);
}

export function isDeterministicOperationalRisk(pred: PredictionResult): boolean {
  return pred.probability === null && pred.disruption_type !== "machine_failure";
}

export function getAlertLines(
  alert: DisruptionAlert,
  snapshot: PlantSnapshot | null
): string[] {
  if (alert.business_impact.affected_production_lines.length > 0) {
    return alert.business_impact.affected_production_lines;
  }
  if (!snapshot) return [];

  const eid = alert.prediction.entity_id;
  const machine = snapshot.machine_readings.find((m) => m.machine_id === eid);
  if (machine) return [machine.production_line_id];

  const inv = snapshot.inventory.find((i) => i.material_id === eid);
  if (inv) return [inv.production_line_id];

  const wf = snapshot.workforce.filter((w) => w.shift_id === eid);
  if (wf.length > 0) return Array.from(new Set(wf.map((w) => w.production_line_id)));

  const line = snapshot.production_lines.find((l) => l.production_line_id === eid);
  if (line) return [line.production_line_id];

  return [];
}

export function inferRecommendationProvenance(
  alert: DisruptionAlert,
  isMockMode: boolean,
  explicitSource?: string
): RecommendationProvenance {
  const rec = alert.recommendation;
  if (!rec) return "unavailable";

  if (
    explicitSource === "mock_adapter" ||
    explicitSource === "mock_scaffold_data" ||
    isMockMode ||
    rec.summary.includes("[MOCK")
  ) {
    return "mock_adapter";
  }

  if (
    explicitSource === "deterministic_fallback" ||
    rec.recommended_intervention_id === HUMAN_REVIEW_INTERVENTION_ID ||
    rec.reasoning.includes(
      "Root causes remain unverified hypotheses pending physical inspection"
    )
  ) {
    return "deterministic_fallback";
  }

  if (
    explicitSource === "ai_engine_llm" ||
    explicitSource === "nvidia_llm" ||
    explicitSource === "live_pipeline"
  ) {
    return "nvidia_nemotron";
  }

  return "unavailable";
}
