/**
 * Shared TypeScript enums matching shared/enums.py + UI navigation identifiers.
 * Owned by: Member 5 — Frontend.
 */

export type DisruptionType =
  | "machine_failure"
  | "material_shortage"
  | "workforce_shortage"
  | "quality_deviation";

export type RiskLevel = "low" | "medium" | "high" | "critical";

export type MachineStatus =
  | "operational"
  | "degraded"
  | "critical"
  | "down"
  | "maintenance";

export type AlertStatus =
  | "open"
  | "acknowledged"
  | "approved"
  | "resolved"
  | "dismissed";

export type ScenarioType =
  | "machine_degradation"
  | "material_shortage"
  | "workforce_shortage"
  | "quality_deviation";

export type OrderPriority = "low" | "medium" | "high" | "critical";

export type PageId =
  | "overview"
  | "monitoring"
  | "workspace"
  | "simulation"
  | "system";

export type WorkspaceTabId = "overview" | "evidence" | "interventions";
