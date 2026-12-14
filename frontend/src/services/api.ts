/**
 * Centralized Axios API client for PlantPulse AI / Cognis.
 * Supports switching between local mock data and the FastAPI backend via VITE_USE_MOCK_DATA.
 * Owned by: Member 5 — Frontend.
 */

import axios, { AxiosError, type AxiosInstance } from "axios";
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
  (import.meta.env.VITE_USE_MOCK_DATA ?? "false").toLowerCase() === "true";

export const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: {
    "Content-Type": "application/json",
  },
});

function formatAxiosError(error: unknown): Error {
  if (axios.isAxiosError(error)) {
    const axiosErr = error as AxiosError<Partial<ApiErrorResponse>>;
    const body = axiosErr.response?.data;
    if (body && typeof body === "object" && body.message) {
      return new Error(`${body.error ?? "api_error"}: ${body.message}`);
    }
    if (axiosErr.response) {
      return new Error(`Request failed (${axiosErr.response.status})`);
    }
    if (axiosErr.code === "ECONNABORTED") {
      return new Error("Backend request timed out.");
    }
    return new Error(
      axiosErr.message || "Unable to reach FastAPI backend."
    );
  }
  return error instanceof Error ? error : new Error("Unexpected API error.");
}

function validateDashboardResponse(data: DashboardResponse): DashboardResponse {
  if (
    !data ||
    typeof data.kpis !== "object" ||
    !data.snapshot ||
    !Array.isArray(data.snapshot.machine_readings) ||
    !Array.isArray(data.top_alerts)
  ) {
    throw new Error("Invalid /api/dashboard response shape received from backend.");
  }
  return data;
}

function validateMachinesResponse(data: MachinesResponse): MachinesResponse {
  if (!data || !Array.isArray(data.machines)) {
    throw new Error("Invalid /api/machines response shape received from backend.");
  }
  return data;
}

function validateAlertsResponse(data: AlertsResponse): AlertsResponse {
  if (!data || !Array.isArray(data.alerts)) {
    throw new Error("Invalid /api/alerts response shape received from backend.");
  }
  return data;
}

async function getJson<T>(path: string): Promise<T> {
  try {
    const res = await apiClient.get<T>(path);
    return res.data;
  } catch (err) {
    throw formatAxiosError(err);
  }
}

async function postJson<T, P = unknown>(path: string, payload?: P): Promise<T> {
  try {
    const res = await apiClient.post<T>(path, payload);
    return res.data;
  } catch (err) {
    throw formatAxiosError(err);
  }
}

export const api = {
  async getHealth(): Promise<HealthResponse> {
    if (USE_MOCK_DATA) return mockHealthResponse;
    return getJson<HealthResponse>("/health");
  },

  async getDashboard(): Promise<DashboardResponse> {
    if (USE_MOCK_DATA) return mockDashboardResponse;
    const data = await getJson<DashboardResponse>("/dashboard");
    return validateDashboardResponse(data);
  },

  async getMachines(): Promise<MachinesResponse> {
    if (USE_MOCK_DATA) return mockMachinesResponse;
    const data = await getJson<MachinesResponse>("/machines");
    return validateMachinesResponse(data);
  },

  async getAlerts(): Promise<AlertsResponse> {
    if (USE_MOCK_DATA) return mockAlertsResponse;
    const data = await getJson<AlertsResponse>("/alerts");
    return validateAlertsResponse(data);
  },

  async getAlertImpact(alertId: string): Promise<AlertImpactResponse> {
    if (USE_MOCK_DATA) return buildMockImpactResponse(alertId);
    return getJson<AlertImpactResponse>(
      `/alerts/${encodeURIComponent(alertId)}/impact`
    );
  },

  async injectScenario(payload: ScenarioRequest): Promise<ScenarioResponse> {
    if (USE_MOCK_DATA) return buildMockScenarioResponse(payload);
    return postJson<ScenarioResponse, ScenarioRequest>("/scenario", payload);
  },

  async simulateInterventions(
    payload: SimulateRequest
  ): Promise<SimulateResponse> {
    if (USE_MOCK_DATA) return buildMockSimulateResponse(payload);
    return postJson<SimulateResponse, SimulateRequest>("/simulate", payload);
  },

  async generateRecommendation(
    payload: RecommendRequest
  ): Promise<RecommendResponse> {
    if (USE_MOCK_DATA) return buildMockRecommendResponse(payload.alert_id);
    return postJson<RecommendResponse, RecommendRequest>("/recommend", payload);
  },

  async approveIntervention(
    alertId: string,
    payload: ApproveInterventionRequest
  ): Promise<ApproveInterventionResponse> {
    if (USE_MOCK_DATA) return buildMockApproveResponse(alertId, payload);
    return postJson<ApproveInterventionResponse, ApproveInterventionRequest>(
      `/alerts/${encodeURIComponent(alertId)}/approve`,
      payload
    );
  },
};
