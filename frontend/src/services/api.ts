/**
 * Centralized API client for PlantPulse AI.
 * Supports switching between local mock data and the FastAPI backend via VITE_USE_MOCK_DATA.
 * Owned by: Member 5 — Frontend.
 */

import {
  buildMockApproveResponse,
  buildMockImpactResponse,
  buildMockRecommendResponse,
  buildMockScenarioResponse,
  buildMockSimulateResponse,
  mockAlertsResponse,
  mockDashboardResponse,
  mockHealthResponse,
  mockMachinesResponse,
} from "../mocks/mockData";
import type {
  AlertImpactResponse,
  AlertsResponse,
  ApiErrorResponse,
  ApproveInterventionRequest,
  ApproveInterventionResponse,
  DashboardResponse,
  HealthResponse,
  MachinesResponse,
  RecommendRequest,
  RecommendResponse,
  ScenarioRequest,
  ScenarioResponse,
  SimulateRequest,
  SimulateResponse,
} from "../types";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api"
).replace(/\/+$/, "");

export const USE_MOCK_DATA =
  (import.meta.env.VITE_USE_MOCK_DATA ?? "true").toLowerCase() === "true";

async function requestJson<T>(
  path: string,
  init?: RequestInit
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
    ...init,
  });

  if (!response.ok) {
    let errorMessage = `Request failed (${response.status})`;
    try {
      const errBody = (await response.json()) as Partial<ApiErrorResponse>;
      if (errBody.message) {
        errorMessage = `${errBody.error ?? "api_error"}: ${errBody.message}`;
      }
    } catch {
      // Keep default HTTP status message if response body is not JSON.
    }
    throw new Error(errorMessage);
  }

  return (await response.json()) as T;
}

export const api = {
  async getHealth(): Promise<HealthResponse> {
    if (USE_MOCK_DATA) return mockHealthResponse;
    return requestJson<HealthResponse>("/health");
  },

  async getDashboard(): Promise<DashboardResponse> {
    if (USE_MOCK_DATA) return mockDashboardResponse;
    return requestJson<DashboardResponse>("/dashboard");
  },

  async getMachines(): Promise<MachinesResponse> {
    if (USE_MOCK_DATA) return mockMachinesResponse;
    return requestJson<MachinesResponse>("/machines");
  },

  async getAlerts(): Promise<AlertsResponse> {
    if (USE_MOCK_DATA) return mockAlertsResponse;
    return requestJson<AlertsResponse>("/alerts");
  },

  async getAlertImpact(alertId: string): Promise<AlertImpactResponse> {
    if (USE_MOCK_DATA) return buildMockImpactResponse(alertId);
    return requestJson<AlertImpactResponse>(
      `/alerts/${encodeURIComponent(alertId)}/impact`
    );
  },

  async injectScenario(payload: ScenarioRequest): Promise<ScenarioResponse> {
    if (USE_MOCK_DATA) return buildMockScenarioResponse(payload);
    return requestJson<ScenarioResponse>("/scenario", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async simulateInterventions(
    payload: SimulateRequest
  ): Promise<SimulateResponse> {
    if (USE_MOCK_DATA) return buildMockSimulateResponse(payload);
    return requestJson<SimulateResponse>("/simulate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async generateRecommendation(
    payload: RecommendRequest
  ): Promise<RecommendResponse> {
    if (USE_MOCK_DATA) return buildMockRecommendResponse(payload.alert_id);
    return requestJson<RecommendResponse>("/recommend", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async approveIntervention(
    alertId: string,
    payload: ApproveInterventionRequest
  ): Promise<ApproveInterventionResponse> {
    if (USE_MOCK_DATA) return buildMockApproveResponse(alertId, payload);
    return requestJson<ApproveInterventionResponse>(
      `/alerts/${encodeURIComponent(alertId)}/approve`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },
};
