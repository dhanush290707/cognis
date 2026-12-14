/**
 * Centralized typed API client for Cognis.
 * Connects directly to FastAPI endpoints by default (VITE_API_BASE_URL=http://localhost:8000/api).
 * Never silently falls back to mock data when the backend fails or returns 501.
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

export const USE_LOCAL_MOCK_DATA =
  (import.meta.env.VITE_USE_MOCK_DATA ?? "false").toLowerCase() === "true";

export class ApiClientError extends Error {
  readonly status: number;
  readonly errorCode: string;
  readonly path: string;
  readonly details?: Record<string, unknown> | null;
  readonly isTimeout: boolean;
  readonly isNetworkError: boolean;

  constructor(params: {
    message: string;
    status: number;
    errorCode: string;
    path: string;
    details?: Record<string, unknown> | null;
    isTimeout?: boolean;
    isNetworkError?: boolean;
  }) {
    super(params.message);
    this.name = "ApiClientError";
    this.status = params.status;
    this.errorCode = params.errorCode;
    this.path = params.path;
    this.details = params.details;
    this.isTimeout = Boolean(params.isTimeout);
    this.isNetworkError = Boolean(params.isNetworkError);
  }

  get isModuleNotImplemented(): boolean {
    return this.status === 501 || this.errorCode === "module_not_implemented";
  }
}

export const ENDPOINT_TIMEOUTS_MS = {
  health: 5000,
  machines: 8000,
  dashboard: 10000,
  alerts: 10000,
  impact: 8000,
  scenario: 10000,
  simulate: 8000,
  recommend: 30000,
  approve: 10000,
} as const;

interface RequestOptions extends RequestInit {
  timeoutMs?: number;
}

async function requestJson<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  const { timeoutMs = 10000, signal: externalSignal, headers, ...rest } = options;
  const controller = new AbortController();
  let timedOut = false;

  const timer = window.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  const onExternalAbort = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort();
    } else {
      externalSignal.addEventListener("abort", onExternalAbort, { once: true });
    }
  }

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      headers: {
        "Content-Type": "application/json",
        ...headers,
      },
      signal: controller.signal,
      ...rest,
    });

    if (!response.ok) {
      let message = `Request failed (${response.status})`;
      let errorCode = `http_${response.status}`;
      let details: Record<string, unknown> | null | undefined;
      try {
        const errBody = (await response.json()) as Partial<ApiErrorResponse>;
        if (errBody.message) message = errBody.message;
        if (errBody.error) errorCode = errBody.error;
        details = errBody.details;
      } catch {
        // Response was not JSON.
      }
      throw new ApiClientError({
        message,
        status: response.status,
        errorCode,
        path,
        details,
      });
    }

    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof ApiClientError) {
      throw err;
    }
    if (err instanceof DOMException && err.name === "AbortError") {
      if (timedOut) {
        throw new ApiClientError({
          message: `Request to ${path} timed out after ${Math.round(timeoutMs / 1000)}s.`,
          status: 408,
          errorCode: "request_timeout",
          path,
          isTimeout: true,
        });
      }
      throw err;
    }
    throw new ApiClientError({
      message:
        err instanceof Error
          ? err.message
          : "Network error reaching Cognis backend.",
      status: 0,
      errorCode: "network_error",
      path,
      isNetworkError: true,
    });
  } finally {
    window.clearTimeout(timer);
    if (externalSignal) {
      externalSignal.removeEventListener("abort", onExternalAbort);
    }
  }
}

export const api = {
  async getHealth(signal?: AbortSignal): Promise<HealthResponse> {
    if (USE_LOCAL_MOCK_DATA) return mockHealthResponse;
    return requestJson<HealthResponse>("/health", {
      signal,
      timeoutMs: ENDPOINT_TIMEOUTS_MS.health,
    });
  },

  async getDashboard(signal?: AbortSignal): Promise<DashboardResponse> {
    if (USE_LOCAL_MOCK_DATA) return mockDashboardResponse;
    return requestJson<DashboardResponse>("/dashboard", {
      signal,
      timeoutMs: ENDPOINT_TIMEOUTS_MS.dashboard,
    });
  },

  async getMachines(signal?: AbortSignal): Promise<MachinesResponse> {
    if (USE_LOCAL_MOCK_DATA) return mockMachinesResponse;
    return requestJson<MachinesResponse>("/machines", {
      signal,
      timeoutMs: ENDPOINT_TIMEOUTS_MS.machines,
    });
  },

  async getAlerts(signal?: AbortSignal): Promise<AlertsResponse> {
    if (USE_LOCAL_MOCK_DATA) return mockAlertsResponse;
    return requestJson<AlertsResponse>("/alerts", {
      signal,
      timeoutMs: ENDPOINT_TIMEOUTS_MS.alerts,
    });
  },

  async getAlertImpact(
    alertId: string,
    signal?: AbortSignal
  ): Promise<AlertImpactResponse> {
    if (USE_LOCAL_MOCK_DATA) return buildMockImpactResponse(alertId);
    return requestJson<AlertImpactResponse>(
      `/alerts/${encodeURIComponent(alertId)}/impact`,
      { signal, timeoutMs: ENDPOINT_TIMEOUTS_MS.impact }
    );
  },

  async injectScenario(
    payload: ScenarioRequest,
    signal?: AbortSignal
  ): Promise<ScenarioResponse> {
    if (USE_LOCAL_MOCK_DATA) return buildMockScenarioResponse(payload);
    return requestJson<ScenarioResponse>("/scenario", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
      timeoutMs: ENDPOINT_TIMEOUTS_MS.scenario,
    });
  },

  async simulateInterventions(
    payload: SimulateRequest,
    signal?: AbortSignal
  ): Promise<SimulateResponse> {
    if (USE_LOCAL_MOCK_DATA) return buildMockSimulateResponse(payload);
    return requestJson<SimulateResponse>("/simulate", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
      timeoutMs: ENDPOINT_TIMEOUTS_MS.simulate,
    });
  },

  async generateRecommendation(
    payload: RecommendRequest,
    signal?: AbortSignal
  ): Promise<RecommendResponse> {
    if (USE_LOCAL_MOCK_DATA) return buildMockRecommendResponse(payload.alert_id);
    return requestJson<RecommendResponse>("/recommend", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
      timeoutMs: ENDPOINT_TIMEOUTS_MS.recommend,
    });
  },

  async approveIntervention(
    alertId: string,
    payload: ApproveInterventionRequest,
    signal?: AbortSignal
  ): Promise<ApproveInterventionResponse> {
    if (USE_LOCAL_MOCK_DATA) return buildMockApproveResponse(alertId, payload);
    return requestJson<ApproveInterventionResponse>(
      `/alerts/${encodeURIComponent(alertId)}/approve`,
      {
        method: "POST",
        body: JSON.stringify(payload),
        signal,
        timeoutMs: ENDPOINT_TIMEOUTS_MS.approve,
      }
    );
  },
};
