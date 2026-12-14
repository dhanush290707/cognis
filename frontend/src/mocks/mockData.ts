/**
 * Clearly labelled mock API responses for independent frontend development.
 * Used when VITE_USE_MOCK_DATA=true.
 * Owned by: Member 5 — Frontend.
 */

import type {
  AlertImpactResponse,
  AlertsResponse,
  ApproveInterventionRequest,
  ApproveInterventionResponse,
  DashboardResponse,
  HealthResponse,
  MachinesResponse,
  RecommendResponse,
  ScenarioRequest,
  ScenarioResponse,
  SimulateRequest,
  SimulateResponse,
} from "../types";

const MOCK_TIMESTAMP = "2026-12-14T07:30:00Z";

export const mockHealthResponse: HealthResponse = {
  status: "ok",
  service: "Cognis",
  version: "0.1.0",
  environment: "frontend-mock",
  use_mock_data: true,
  nvidia_configured: false,
  database_ready: true,
  timestamp: MOCK_TIMESTAMP,
};

export const mockDashboardResponse: DashboardResponse = {
  is_mock: true,
  data_source: "frontend_mock_scaffold",
  kpis: {
    overall_oee_percent: 88.3,
    active_alerts_count: 2,
    critical_machines_count: 1,
    total_expected_loss_inr: 566700,
    currency: "INR",
  },
  snapshot: {
    timestamp: MOCK_TIMESTAMP,
    machine_readings: [
      {
        machine_id: "M-A1",
        production_line_id: "LINE-A",
        timestamp: MOCK_TIMESTAMP,
        temperature_c: 71.4,
        vibration_mm_s: 2.1,
        operating_hours: 1420,
        hours_since_maintenance: 110,
        cycle_time_seconds: 18.2,
        machine_status: "operational",
      },
      {
        machine_id: "M-A2",
        production_line_id: "LINE-A",
        timestamp: MOCK_TIMESTAMP,
        temperature_c: 92.8,
        vibration_mm_s: 6.9,
        operating_hours: 2890,
        hours_since_maintenance: 465,
        cycle_time_seconds: 24.6,
        machine_status: "critical",
      },
      {
        machine_id: "M-A3",
        production_line_id: "LINE-A",
        timestamp: MOCK_TIMESTAMP,
        temperature_c: 74.0,
        vibration_mm_s: 2.4,
        operating_hours: 1650,
        hours_since_maintenance: 140,
        cycle_time_seconds: 18.5,
        machine_status: "operational",
      },
      {
        machine_id: "M-B1",
        production_line_id: "LINE-B",
        timestamp: MOCK_TIMESTAMP,
        temperature_c: 69.5,
        vibration_mm_s: 1.9,
        operating_hours: 1120,
        hours_since_maintenance: 80,
        cycle_time_seconds: 21.0,
        machine_status: "operational",
      },
      {
        machine_id: "M-B2",
        production_line_id: "LINE-B",
        timestamp: MOCK_TIMESTAMP,
        temperature_c: 81.2,
        vibration_mm_s: 4.3,
        operating_hours: 2210,
        hours_since_maintenance: 310,
        cycle_time_seconds: 22.9,
        machine_status: "degraded",
      },
      {
        machine_id: "M-B3",
        production_line_id: "LINE-B",
        timestamp: MOCK_TIMESTAMP,
        temperature_c: 70.1,
        vibration_mm_s: 2.0,
        operating_hours: 980,
        hours_since_maintenance: 65,
        cycle_time_seconds: 20.8,
        machine_status: "operational",
      },
      {
        machine_id: "M-C1",
        production_line_id: "LINE-C",
        timestamp: MOCK_TIMESTAMP,
        temperature_c: 68.2,
        vibration_mm_s: 1.7,
        operating_hours: 890,
        hours_since_maintenance: 50,
        cycle_time_seconds: 15.4,
        machine_status: "operational",
      },
      {
        machine_id: "M-C2",
        production_line_id: "LINE-C",
        timestamp: MOCK_TIMESTAMP,
        temperature_c: 72.0,
        vibration_mm_s: 2.2,
        operating_hours: 1310,
        hours_since_maintenance: 125,
        cycle_time_seconds: 15.9,
        machine_status: "operational",
      },
      {
        machine_id: "M-C3",
        production_line_id: "LINE-C",
        timestamp: MOCK_TIMESTAMP,
        temperature_c: 70.6,
        vibration_mm_s: 2.0,
        operating_hours: 1190,
        hours_since_maintenance: 95,
        cycle_time_seconds: 15.6,
        machine_status: "operational",
      },
    ],
    inventory: [
      {
        material_id: "MAT-STEEL",
        production_line_id: "LINE-A",
        available_quantity: 640,
        hourly_consumption: 120,
        replenishment_eta_hours: 3.5,
        minimum_stock_level: 400,
      },
      {
        material_id: "MAT-POLYMER",
        production_line_id: "LINE-B",
        available_quantity: 210,
        hourly_consumption: 140,
        replenishment_eta_hours: 4.0,
        minimum_stock_level: 350,
      },
      {
        material_id: "MAT-ELECTRONICS",
        production_line_id: "LINE-C",
        available_quantity: 980,
        hourly_consumption: 95,
        replenishment_eta_hours: 2.0,
        minimum_stock_level: 300,
      },
    ],
    workforce: [
      {
        shift_id: "SHIFT-MORNING",
        production_line_id: "LINE-A",
        required_workers: 14,
        available_workers: 14,
      },
      {
        shift_id: "SHIFT-AFTERNOON",
        production_line_id: "LINE-B",
        required_workers: 12,
        available_workers: 10,
      },
      {
        shift_id: "SHIFT-NIGHT",
        production_line_id: "LINE-C",
        required_workers: 10,
        available_workers: 10,
      },
    ],
    quality: [
      {
        production_line_id: "LINE-A",
        timestamp: MOCK_TIMESTAMP,
        inspected_units: 200,
        rejected_units: 6,
        defect_rate: 0.03,
      },
      {
        production_line_id: "LINE-B",
        timestamp: MOCK_TIMESTAMP,
        inspected_units: 160,
        rejected_units: 11,
        defect_rate: 0.0688,
      },
      {
        production_line_id: "LINE-C",
        timestamp: MOCK_TIMESTAMP,
        inspected_units: 240,
        rejected_units: 4,
        defect_rate: 0.0167,
      },
    ],
    production_lines: [
      {
        production_line_id: "LINE-A",
        name: "Precision Stamping Line A",
        target_units_per_hour: 120,
        actual_units_per_hour: 96,
        cost_per_downtime_hour: 85000,
      },
      {
        production_line_id: "LINE-B",
        name: "Polymer Molding Line B",
        target_units_per_hour: 100,
        actual_units_per_hour: 84,
        cost_per_downtime_hour: 68000,
      },
      {
        production_line_id: "LINE-C",
        name: "Final Electronics Assembly Line C",
        target_units_per_hour: 140,
        actual_units_per_hour: 138,
        cost_per_downtime_hour: 110000,
      },
    ],
    customer_orders: [
      {
        order_id: "ORD-101",
        production_line_id: "LINE-A",
        quantity: 1200,
        remaining_quantity: 480,
        delivery_deadline: "2026-12-14T13:30:00Z",
        priority: "critical",
        delay_penalty: 150000,
      },
      {
        order_id: "ORD-102",
        production_line_id: "LINE-A",
        quantity: 800,
        remaining_quantity: 320,
        delivery_deadline: "2026-12-14T19:30:00Z",
        priority: "high",
        delay_penalty: 75000,
      },
      {
        order_id: "ORD-103",
        production_line_id: "LINE-B",
        quantity: 900,
        remaining_quantity: 510,
        delivery_deadline: "2026-12-14T15:30:00Z",
        priority: "high",
        delay_penalty: 95000,
      },
      {
        order_id: "ORD-104",
        production_line_id: "LINE-B",
        quantity: 600,
        remaining_quantity: 220,
        delivery_deadline: "2026-12-15T01:30:00Z",
        priority: "medium",
        delay_penalty: 40000,
      },
      {
        order_id: "ORD-105",
        production_line_id: "LINE-C",
        quantity: 1500,
        remaining_quantity: 600,
        delivery_deadline: "2026-12-14T17:30:00Z",
        priority: "critical",
        delay_penalty: 180000,
      },
    ],
  },
  top_alerts: [
    {
      alert_id: "ALT-MOCK-001",
      prediction: {
        entity_id: "M-A2",
        disruption_type: "machine_failure",
        probability: 0.84,
        anomaly_score: 0.79,
        prediction_window_minutes: 60,
        risk_level: "critical",
        contributing_factors: [
          "MOCK_SCAFFOLD: Temperature 92.8°C above nominal range",
          "MOCK_SCAFFOLD: Vibration 6.9 mm/s elevated",
        ],
        timestamp: MOCK_TIMESTAMP,
      },
      business_impact: {
        affected_production_lines: ["LINE-A", "LINE-C"],
        affected_customer_orders: ["ORD-101", "ORD-105"],
        estimated_downtime_hours: 3.5,
        estimated_units_lost: 420,
        estimated_financial_loss: 447500,
        expected_financial_loss: 375900,
      },
      interventions: [
        {
          intervention_id: "INT-MOCK-001",
          title: "Immediate Preventive Bearing Swap & Reroute",
          description:
            "Pause M-A2 for 45-minute bearing replacement and temporarily route priority batch to M-A3.",
          intervention_cost: 48000,
          estimated_residual_loss: 72000,
          estimated_total_cost: 120000,
          estimated_savings: 255900,
          estimated_delay_minutes: 45,
          feasible: true,
          feasibility_reason: "Maintenance crew and spare kit available.",
        },
      ],
      recommendation: {
        summary:
          "[MOCK SCAFFOLD] High probability of M-A2 spindle failure within 60 minutes.",
        likely_root_causes: ["Bearing wear after 465h since maintenance"],
        recommended_intervention_id: "INT-MOCK-001",
        reasoning:
          "Preventive swap avoids a 3.5-hour unscheduled stoppage and saves ₹2,55,900.",
        urgency: "critical",
        suggested_department: "Predictive Maintenance",
      },
      status: "open",
      created_at: MOCK_TIMESTAMP,
    },
    {
      alert_id: "ALT-MOCK-002",
      prediction: {
        entity_id: "MAT-POLYMER",
        disruption_type: "material_shortage",
        probability: 0.72,
        anomaly_score: 0.61,
        prediction_window_minutes: 60,
        risk_level: "high",
        contributing_factors: [
          "MOCK_SCAFFOLD: Polymer stock below safety threshold",
        ],
        timestamp: MOCK_TIMESTAMP,
      },
      business_impact: {
        affected_production_lines: ["LINE-B"],
        affected_customer_orders: ["ORD-103"],
        estimated_downtime_hours: 2.5,
        estimated_units_lost: 250,
        estimated_financial_loss: 265000,
        expected_financial_loss: 190800,
      },
      interventions: [
        {
          intervention_id: "INT-MOCK-003",
          title: "Expedite Buffer Transfer from Warehouse B",
          description: "Transfer 300 kg emergency polymer reserve.",
          intervention_cost: 28000,
          estimated_residual_loss: 32000,
          estimated_total_cost: 60000,
          estimated_savings: 130800,
          estimated_delay_minutes: 20,
          feasible: true,
          feasibility_reason: "Reserve stock confirmed available.",
        },
      ],
      recommendation: null,
      status: "open",
      created_at: MOCK_TIMESTAMP,
    },
  ],
};

export const mockMachinesResponse: MachinesResponse = {
  is_mock: true,
  data_source: "frontend_mock_scaffold",
  machines: mockDashboardResponse.snapshot.machine_readings,
  total_count: mockDashboardResponse.snapshot.machine_readings.length,
};

export const mockAlertsResponse: AlertsResponse = {
  is_mock: true,
  data_source: "frontend_mock_scaffold",
  alerts: mockDashboardResponse.top_alerts,
  total_count: mockDashboardResponse.top_alerts.length,
};

export function buildMockImpactResponse(alertId: string): AlertImpactResponse {
  const alert =
    mockDashboardResponse.top_alerts.find((a) => a.alert_id === alertId) ??
    mockDashboardResponse.top_alerts[0];
  return {
    is_mock: true,
    data_source: "frontend_mock_scaffold",
    alert_id: alert.alert_id,
    business_impact: alert.business_impact,
    dependency_path: [
      alert.prediction.entity_id,
      ...alert.business_impact.affected_production_lines,
      ...alert.business_impact.affected_customer_orders,
    ],
  };
}

export function buildMockScenarioResponse(
  payload: ScenarioRequest
): ScenarioResponse {
  const now = new Date().toISOString();
  const disruptionMap = {
    machine_degradation: "machine_failure",
    material_shortage: "material_shortage",
    workforce_shortage: "workforce_shortage",
    quality_deviation: "quality_deviation",
  } as const;
  const severity = payload.severity ?? 0.85;
  const freshAlert = {
    ...mockDashboardResponse.top_alerts[0],
    alert_id: `ALT-MOCK-SCENARIO-${payload.entity_id}-${Date.now()}`,
    prediction: {
      entity_id: payload.entity_id,
      disruption_type: disruptionMap[payload.scenario_type],
      probability:
        payload.scenario_type === "machine_degradation"
          ? Math.min(0.95, Math.max(0.5, severity))
          : null,
      anomaly_score:
        payload.scenario_type === "machine_degradation" ? -0.18 : null,
      prediction_window_minutes: 60,
      risk_level: severity >= 0.75 ? ("critical" as const) : ("high" as const),
      contributing_factors: [
        `MOCK_SCAFFOLD: Simulated ${payload.scenario_type} injected on ${payload.entity_id}`,
      ],
      timestamp: now,
    },
    recommendation: null,
    status: "open" as const,
    created_at: now,
  };

  return {
    is_mock: true,
    data_source: "frontend_mock_scaffold",
    scenario_type: payload.scenario_type,
    entity_id: payload.entity_id,
    message: `Mock scenario '${payload.scenario_type}' triggered on '${payload.entity_id}'.`,
    snapshot: mockDashboardResponse.snapshot,
    generated_alerts: [freshAlert, ...mockDashboardResponse.top_alerts],
  };
}

export function buildMockSimulateResponse(
  payload: SimulateRequest
): SimulateResponse {
  const alert =
    mockDashboardResponse.top_alerts.find(
      (a) => a.alert_id === payload.alert_id
    ) ?? mockDashboardResponse.top_alerts[0];
  return {
    is_mock: true,
    data_source: "frontend_mock_scaffold",
    alert_id: payload.alert_id,
    baseline_expected_loss_inr:
      alert.business_impact.expected_financial_loss ??
      alert.business_impact.estimated_financial_loss,
    interventions: alert.interventions,
    best_intervention_id: alert.interventions[0]?.intervention_id ?? null,
  };
}

export function buildMockRecommendResponse(alertId: string): RecommendResponse {
  const alert =
    mockDashboardResponse.top_alerts.find((a) => a.alert_id === alertId) ??
    mockDashboardResponse.top_alerts[0];
  return {
    is_mock: true,
    data_source: "frontend_mock_scaffold",
    alert_id: alertId,
    recommendation: alert.recommendation ?? {
      summary: `[MOCK SCAFFOLD] Recommended action for ${alert.prediction.entity_id}.`,
      likely_root_causes: alert.prediction.contributing_factors,
      recommended_intervention_id:
        alert.interventions[0]?.intervention_id ?? "INT-MOCK-001",
      reasoning: "Maximizes net savings in INR while keeping delivery risk low.",
      urgency: alert.prediction.risk_level,
      suggested_department: "Plant Operations",
    },
  };
}

export function buildMockApproveResponse(
  alertId: string,
  payload: ApproveInterventionRequest
): ApproveInterventionResponse {
  return {
    is_mock: true,
    data_source: "frontend_mock_scaffold",
    alert_id: alertId,
    intervention_id: payload.intervention_id,
    new_status: "approved",
    simulated_only: true,
    message: `Mock approval recorded for '${payload.intervention_id}' (simulated state only).`,
    approved_at: new Date().toISOString(),
  };
}
