/**
 * Shared TypeScript interfaces matching Pydantic models in shared/schemas.py.
 * Timestamps use ISO 8601 strings; financial values are in INR; probabilities are in [0, 1].
 * Owned by: Member 5 — Frontend.
 */

import type {
  AlertStatus,
  DisruptionType,
  MachineStatus,
  OrderPriority,
  RiskLevel,
  ScenarioType,
} from "./enums";

export interface MachineReading {
  machine_id: string;
  production_line_id: string;
  timestamp: string;
  temperature_c: number;
  vibration_mm_s: number;
  operating_hours: number;
  hours_since_maintenance: number;
  cycle_time_seconds: number;
  machine_status: MachineStatus;
}

export interface InventoryStatus {
  material_id: string;
  production_line_id: string;
  available_quantity: number;
  hourly_consumption: number;
  replenishment_eta_hours: number;
  minimum_stock_level: number;
}

export interface WorkforceStatus {
  shift_id: string;
  production_line_id: string;
  required_workers: number;
  available_workers: number;
}

export interface QualityReading {
  production_line_id: string;
  timestamp: string;
  inspected_units: number;
  rejected_units: number;
  defect_rate: number;
}

export interface ProductionLine {
  production_line_id: string;
  name: string;
  target_units_per_hour: number;
  actual_units_per_hour: number;
  cost_per_downtime_hour: number;
}

export interface CustomerOrder {
  order_id: string;
  production_line_id: string;
  quantity: number;
  remaining_quantity: number;
  delivery_deadline: string;
  priority: OrderPriority;
  delay_penalty: number;
}

export interface PlantSnapshot {
  timestamp: string;
  machine_readings: MachineReading[];
  inventory: InventoryStatus[];
  workforce: WorkforceStatus[];
  quality: QualityReading[];
  production_lines: ProductionLine[];
  customer_orders: CustomerOrder[];
}

export interface PredictionResult {
  entity_id: string;
  disruption_type: DisruptionType;
  probability: number | null;
  anomaly_score: number | null;
  prediction_window_minutes: number;
  risk_level: RiskLevel;
  contributing_factors: string[];
  timestamp: string;
}

export interface BusinessImpact {
  affected_production_lines: string[];
  affected_customer_orders: string[];
  estimated_downtime_hours: number;
  estimated_units_lost: number;
  estimated_financial_loss: number;
  expected_financial_loss: number | null;
}

export interface Intervention {
  intervention_id: string;
  title: string;
  description: string;
  intervention_cost: number;
  estimated_residual_loss: number;
  estimated_total_cost: number;
  estimated_savings: number;
  estimated_delay_minutes: number;
  feasible: boolean;
  feasibility_reason: string;
}

export interface AIRecommendation {
  summary: string;
  likely_root_causes: string[];
  recommended_intervention_id: string;
  reasoning: string;
  urgency: RiskLevel;
  suggested_department: string;
}

export interface DisruptionAlert {
  alert_id: string;
  prediction: PredictionResult;
  business_impact: BusinessImpact;
  interventions: Intervention[];
  recommendation: AIRecommendation | null;
  status: AlertStatus;
  created_at: string;
}

export interface ApiErrorResponse {
  error: string;
  message: string;
  details?: Record<string, unknown> | null;
  timestamp: string;
  path: string;
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  use_mock_data: boolean;
  nvidia_configured: boolean;
  database_ready: boolean;
  timestamp: string;
}

export interface DashboardKPIs {
  overall_oee_percent: number;
  active_alerts_count: number;
  critical_machines_count: number;
  total_expected_loss_inr: number;
  currency: string;
}

export interface DashboardResponse {
  is_mock: boolean;
  data_source: string;
  kpis: DashboardKPIs;
  snapshot: PlantSnapshot;
  top_alerts: DisruptionAlert[];
}

export interface MachinesResponse {
  is_mock: boolean;
  data_source: string;
  machines: MachineReading[];
  total_count: number;
}

export interface AlertsResponse {
  is_mock: boolean;
  data_source: string;
  alerts: DisruptionAlert[];
  total_count: number;
}

export interface AlertImpactResponse {
  is_mock: boolean;
  data_source: string;
  alert_id: string;
  business_impact: BusinessImpact;
  dependency_path: string[];
}

export interface ScenarioRequest {
  scenario_type: ScenarioType;
  entity_id: string;
  severity?: number;
  request_id?: string;
}

export interface ScenarioResponse {
  is_mock: boolean;
  data_source: string;
  scenario_type: ScenarioType;
  entity_id: string;
  message: string;
  snapshot: PlantSnapshot;
  generated_alerts: DisruptionAlert[];
}

export interface SimulateRequest {
  alert_id: string;
  intervention_ids?: string[];
}

export interface SimulateResponse {
  is_mock: boolean;
  data_source: string;
  alert_id: string;
  baseline_expected_loss_inr: number;
  interventions: Intervention[];
  best_intervention_id: string | null;
}

export interface RecommendRequest {
  alert_id: string;
}

export interface RecommendResponse {
  is_mock: boolean;
  data_source: string;
  alert_id: string;
  recommendation: AIRecommendation;
}

export interface ApproveInterventionRequest {
  intervention_id: string;
  approved_by?: string;
  notes?: string;
}

export interface ApproveInterventionResponse {
  is_mock: boolean;
  data_source: string;
  alert_id: string;
  intervention_id: string;
  new_status: AlertStatus;
  simulated_only: boolean;
  message: string;
  approved_at: string;
}

export interface TelemetrySamplePoint {
  timestamp: string;
  label: string;
  temperature_c: number;
  vibration_mm_s: number;
  cycle_time_seconds: number;
  line_actual_units_per_hour: number | null;
}

export type RecommendationProvenance =
  | "nvidia_nemotron"
  | "deterministic_fallback"
  | "mock_adapter"
  | "unavailable";

export interface ToastMessage {
  id: string;
  tone: "info" | "success" | "warning" | "error";
  title: string;
  description?: string;
}
