import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api, ApiClientError } from "../services/api";
import type {
  AIRecommendation,
  AlertImpactResponse,
  ApproveInterventionRequest,
  ApproveInterventionResponse,
  DashboardKPIs,
  DisruptionAlert,
  HealthResponse,
  MachineReading,
  PageId,
  PlantSnapshot,
  RecommendationProvenance,
  ScenarioRequest,
  ScenarioResponse,
  SimulateResponse,
  TelemetrySamplePoint,
  ToastMessage,
  WorkspaceTabId,
} from "../types";
import {
  formatShortTime,
  inferRecommendationProvenance,
  sortAlertsBySeverity,
} from "../utils/formatters";

export type ConnectionStatus = "connected" | "degraded" | "offline";

export interface RecommendationEntry {
  data: AIRecommendation | null;
  provenance: RecommendationProvenance;
  loading: boolean;
  error: string | null;
}

interface CognisContextValue {
  activePage: PageId;
  setActivePage: (page: PageId) => void;
  workspaceTab: WorkspaceTabId;
  setWorkspaceTab: (tab: WorkspaceTabId) => void;
  openAlertInWorkspace: (alertId: string, tab?: WorkspaceTabId) => void;
  openAlertInIntelligence: (alertId: string) => void;
  openAlertInDecisionCenter: (alertId: string) => void;

  health: HealthResponse | null;
  snapshot: PlantSnapshot | null;
  kpis: DashboardKPIs | null;
  machines: MachineReading[];
  alerts: DisruptionAlert[];
  isMockMode: boolean;
  dataSource: string;

  selectedAlertId: string | null;
  setSelectedAlertId: (id: string | null) => void;
  selectedMachineId: string | null;
  setSelectedMachineId: (id: string | null) => void;

  sessionHistory: Record<string, TelemetrySamplePoint[]>;
  impactCache: Record<string, AlertImpactResponse>;
  simulationCache: Record<string, SimulateResponse>;
  recommendationMap: Record<string, RecommendationEntry>;
  decisionLoadingMap: Record<string, boolean>;

  loading: boolean;
  refreshing: boolean;
  scenarioSubmitting: boolean;
  pollingEnabled: boolean;
  setPollingEnabled: (enabled: boolean) => void;
  lastUpdated: string | null;
  connectionStatus: ConnectionStatus;
  error: string | null;
  decisionEnginePending: boolean;
  pendingReason: string | null;

  toasts: ToastMessage[];
  dismissToast: (id: string) => void;
  pushToast: (toast: Omit<ToastMessage, "id">) => void;

  refreshAll: (options?: { silent?: boolean }) => Promise<void>;
  triggerScenario: (payload: ScenarioRequest) => Promise<ScenarioResponse>;
  loadDecisionDetails: (alertId: string) => Promise<void>;
  requestRecommendation: (alertId: string) => Promise<void>;
  approveSelectedIntervention: (
    alertId: string,
    payload: ApproveInterventionRequest
  ) => Promise<ApproveInterventionResponse>;
}

const CognisContext = createContext<CognisContextValue | null>(null);

const MAX_SESSION_POINTS = 30;
const POLL_INTERVAL_MS = 15000;

function createScenarioRequestId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `scen-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function isAbortError(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError";
}

function appendSessionTelemetry(
  prev: Record<string, TelemetrySamplePoint[]>,
  machines: MachineReading[],
  snapshot: PlantSnapshot | null
): Record<string, TelemetrySamplePoint[]> {
  if (machines.length === 0) return prev;

  const lineActualMap: Record<string, number> = {};
  if (snapshot) {
    for (const line of snapshot.production_lines) {
      lineActualMap[line.production_line_id] = line.actual_units_per_hour;
    }
  }

  const next = { ...prev };
  for (const m of machines) {
    const existing = next[m.machine_id] ?? [];
    const last = existing[existing.length - 1];
    const lineActual = lineActualMap[m.production_line_id] ?? null;

    const sameAsLast =
      last &&
      last.timestamp === m.timestamp &&
      last.temperature_c === m.temperature_c &&
      last.vibration_mm_s === m.vibration_mm_s &&
      last.cycle_time_seconds === m.cycle_time_seconds;

    if (sameAsLast) continue;

    const point: TelemetrySamplePoint = {
      timestamp: m.timestamp,
      label: formatShortTime(m.timestamp),
      temperature_c: m.temperature_c,
      vibration_mm_s: m.vibration_mm_s,
      cycle_time_seconds: m.cycle_time_seconds,
      line_actual_units_per_hour: lineActual,
    };

    const updated = [...existing, point];
    next[m.machine_id] =
      updated.length > MAX_SESSION_POINTS
        ? updated.slice(updated.length - MAX_SESSION_POINTS)
        : updated;
  }
  return next;
}

export function CognisProvider({ children }: { children: ReactNode }) {
  const [activePage, setActivePage] = useState<PageId>("overview");
  const [workspaceTab, setWorkspaceTab] = useState<WorkspaceTabId>("overview");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [snapshot, setSnapshot] = useState<PlantSnapshot | null>(null);
  const [kpis, setKpis] = useState<DashboardKPIs | null>(null);
  const [machines, setMachines] = useState<MachineReading[]>([]);
  const [alerts, setAlerts] = useState<DisruptionAlert[]>([]);
  const [isMockMode, setIsMockMode] = useState<boolean>(false);
  const [dataSource, setDataSource] = useState<string>("connecting");

  const [selectedAlertId, setSelectedAlertId] = useState<string | null>(null);
  const [selectedMachineId, setSelectedMachineId] = useState<string | null>(null);

  const [sessionHistory, setSessionHistory] = useState<
    Record<string, TelemetrySamplePoint[]>
  >({});
  const [impactCache, setImpactCache] = useState<
    Record<string, AlertImpactResponse>
  >({});
  const [simulationCache, setSimulationCache] = useState<
    Record<string, SimulateResponse>
  >({});
  const [recommendationMap, setRecommendationMap] = useState<
    Record<string, RecommendationEntry>
  >({});
  const [decisionLoadingMap, setDecisionLoadingMap] = useState<
    Record<string, boolean>
  >({});

  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [scenarioSubmitting, setScenarioSubmitting] = useState<boolean>(false);
  const [pollingEnabled, setPollingEnabled] = useState<boolean>(false);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);
  const [connectionStatus, setConnectionStatus] =
    useState<ConnectionStatus>("offline");
  const [error, setError] = useState<string | null>(null);
  const [decisionEnginePending, setDecisionEnginePending] =
    useState<boolean>(false);
  const [pendingReason, setPendingReason] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const refreshControllerRef = useRef<AbortController | null>(null);
  const requestSeqRef = useRef<number>(0);
  const scenarioInFlightRef = useRef<boolean>(false);
  const recInFlightRef = useRef<Set<string>>(new Set());
  const alertsRef = useRef<DisruptionAlert[]>([]);
  alertsRef.current = alerts;

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback((toast: Omit<ToastMessage, "id">) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev.slice(-3), { ...toast, id }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 5000);
  }, []);

  const syncDerivedState = useCallback(
    (
      nextSnapshot: PlantSnapshot | null,
      nextMachines: MachineReading[],
      nextAlerts: DisruptionAlert[],
      mockFlag: boolean,
      sourceLabel: string
    ) => {
      const sortedAlerts = sortAlertsBySeverity(nextAlerts);
      setSnapshot(nextSnapshot);
      setMachines(nextMachines);
      setAlerts(sortedAlerts);
      setIsMockMode(mockFlag);
      setDataSource(sourceLabel);

      if (nextMachines.length > 0) {
        setSessionHistory((prev) =>
          appendSessionTelemetry(prev, nextMachines, nextSnapshot)
        );
        setSelectedMachineId((prev) =>
          prev && nextMachines.some((m) => m.machine_id === prev)
            ? prev
            : nextMachines[0].machine_id
        );
      }

      if (sortedAlerts.length > 0) {
        setSelectedAlertId((prev) =>
          prev && sortedAlerts.some((a) => a.alert_id === prev)
            ? prev
            : sortedAlerts[0].alert_id
        );
        setRecommendationMap((prev) => {
          const next = { ...prev };
          for (const alert of sortedAlerts) {
            if (alert.recommendation) {
              next[alert.alert_id] = {
                data: alert.recommendation,
                provenance: inferRecommendationProvenance(
                  alert,
                  mockFlag,
                  sourceLabel
                ),
                loading: false,
                error: null,
              };
            }
          }
          return next;
        });
      } else {
        setSelectedAlertId(null);
      }
    },
    []
  );

  const refreshAll = useCallback(
    async (options?: { silent?: boolean }) => {
      refreshControllerRef.current?.abort();
      const controller = new AbortController();
      refreshControllerRef.current = controller;
      const seq = ++requestSeqRef.current;

      if (!options?.silent) {
        setRefreshing(true);
      }

      try {
        const [healthRes, dashboardRes, machinesRes, alertsRes] =
          await Promise.allSettled([
            api.getHealth(controller.signal),
            api.getDashboard(controller.signal),
            api.getMachines(controller.signal),
            api.getAlerts(controller.signal),
          ]);

        if (seq !== requestSeqRef.current) return;

        // If every call aborted due to newer refresh, bail out silently
        const allAborted = [healthRes, dashboardRes, machinesRes, alertsRes].every(
          (r) => r.status === "rejected" && isAbortError(r.reason)
        );
        if (allAborted) return;

        let nextHealth: HealthResponse | null = null;
        if (healthRes.status === "fulfilled") {
          nextHealth = healthRes.value;
          setHealth(healthRes.value);
        }

        const machinesData =
          machinesRes.status === "fulfilled" ? machinesRes.value : null;
        const dashData =
          dashboardRes.status === "fulfilled" ? dashboardRes.value : null;
        const alertsData =
          alertsRes.status === "fulfilled" ? alertsRes.value : null;

        const pending501Error = [dashboardRes, alertsRes]
          .filter(
            (r): r is PromiseRejectedResult =>
              r.status === "rejected" &&
              r.reason instanceof ApiClientError &&
              r.reason.isModuleNotImplemented
          )
          .map((r) => r.reason as ApiClientError)[0];

        const dataSourceValue =
          dashData?.data_source ?? alertsData?.data_source ?? "";
        const partialDecisionPending =
          dataSourceValue === "live_data_and_ai_decision_pending";

        if (pending501Error) {
          setDecisionEnginePending(true);
          setPendingReason(pending501Error.message);
        } else if (partialDecisionPending) {
          setDecisionEnginePending(true);
          setPendingReason(
            "Live plant telemetry and AI disruption predictions are active; Decision Engine financial impact, cascading paths, and interventions are pending integration."
          );
        } else if (dashData || alertsData) {
          setDecisionEnginePending(false);
          setPendingReason(null);
        }

        if (dashData) {
          setKpis(dashData.kpis);
          const resolvedMachines =
            machinesData?.machines ?? dashData.snapshot.machine_readings;
          const resolvedAlerts = alertsData?.alerts ?? dashData.top_alerts;
          syncDerivedState(
            dashData.snapshot,
            resolvedMachines,
            resolvedAlerts,
            dashData.is_mock,
            dashData.data_source
          );
          setConnectionStatus("connected");
          setError(null);
          setLastUpdated(new Date().toISOString());
        } else if (machinesData || nextHealth) {
          // Partial availability (e.g., Decision Engine pending 501 while /health and /machines work)
          if (machinesData) {
            syncDerivedState(
              null,
              machinesData.machines,
              alertsData?.alerts ?? [],
              machinesData.is_mock,
              machinesData.data_source
            );
          }
          setKpis(null);
          setConnectionStatus(pending501Error ? "degraded" : "connected");
          setError(
            pending501Error
              ? null
              : "Dashboard data could not be loaded from backend."
          );
          setLastUpdated(new Date().toISOString());
        } else {
          // Offline / network failure
          const firstErr =
            healthRes.status === "rejected"
              ? healthRes.reason
              : dashboardRes.status === "rejected"
                ? dashboardRes.reason
                : null;
          setConnectionStatus("offline");
          setError(
            firstErr instanceof Error
              ? firstErr.message
              : "Unable to connect to Cognis FastAPI backend."
          );
        }
      } finally {
        if (seq === requestSeqRef.current) {
          setLoading(false);
          setRefreshing(false);
        }
      }
    },
    [syncDerivedState]
  );

  useEffect(() => {
    void refreshAll();
    return () => {
      refreshControllerRef.current?.abort();
    };
  }, [refreshAll]);

  // Controlled non-overlapping polling loop (schedules next tick only after completion)
  useEffect(() => {
    if (!pollingEnabled) return;
    let cancelled = false;
    let timerId: number | undefined;

    const scheduleNext = () => {
      if (cancelled) return;
      timerId = window.setTimeout(async () => {
        if (cancelled) return;
        await refreshAll({ silent: true });
        scheduleNext();
      }, POLL_INTERVAL_MS);
    };

    scheduleNext();
    return () => {
      cancelled = true;
      if (timerId !== undefined) window.clearTimeout(timerId);
    };
  }, [pollingEnabled, refreshAll]);

  const requestRecommendation = useCallback(
    async (alertId: string) => {
      if (recInFlightRef.current.has(alertId)) {
        return;
      }
      recInFlightRef.current.add(alertId);

      setRecommendationMap((prev) => ({
        ...prev,
        [alertId]: {
          data: prev[alertId]?.data ?? null,
          provenance: prev[alertId]?.provenance ?? "unavailable",
          loading: true,
          error: null,
        },
      }));

      try {
        const res = await api.generateRecommendation({ alert_id: alertId });
        const targetAlert = alertsRef.current.find((a) => a.alert_id === alertId);
        const placeholderAlert: DisruptionAlert = targetAlert
          ? { ...targetAlert, recommendation: res.recommendation }
          : {
              alert_id: alertId,
              prediction: {
                entity_id: alertId,
                disruption_type: "machine_failure",
                probability: null,
                anomaly_score: null,
                prediction_window_minutes: 60,
                risk_level: res.recommendation.urgency,
                contributing_factors: [],
                timestamp: new Date().toISOString(),
              },
              business_impact: {
                affected_production_lines: [],
                affected_customer_orders: [],
                estimated_downtime_hours: 0,
                estimated_units_lost: 0,
                estimated_financial_loss: 0,
                expected_financial_loss: null,
              },
              interventions: [],
              recommendation: res.recommendation,
              status: "open",
              created_at: new Date().toISOString(),
            };

        const provenance = inferRecommendationProvenance(
          placeholderAlert,
          res.is_mock,
          res.data_source
        );

        setRecommendationMap((prev) => ({
          ...prev,
          [alertId]: {
            data: res.recommendation,
            provenance,
            loading: false,
            error: null,
          },
        }));

        setAlerts((prev) =>
          prev.map((a) =>
            a.alert_id === alertId
              ? { ...a, recommendation: res.recommendation }
              : a
          )
        );
        pushToast({
          tone: "success",
          title: "AI Recommendation Ready",
          description: `Generated guidance for ${alertId}.`,
        });
      } catch (err) {
        const message =
          err instanceof Error
            ? err.message
            : "Failed to generate recommendation.";
        setRecommendationMap((prev) => ({
          ...prev,
          [alertId]: {
            data: null,
            provenance: "unavailable",
            loading: false,
            error: message,
          },
        }));
        pushToast({
          tone: "error",
          title: "Recommendation Failed",
          description: message,
        });
      } finally {
        recInFlightRef.current.delete(alertId);
      }
    },
    [pushToast]
  );

  const triggerScenario = useCallback(
    async (payload: ScenarioRequest): Promise<ScenarioResponse> => {
      if (scenarioInFlightRef.current) {
        throw new ApiClientError({
          message: "Scenario injection is already in progress.",
          status: 409,
          errorCode: "scenario_in_progress",
          path: "/scenario",
        });
      }

      scenarioInFlightRef.current = true;
      setScenarioSubmitting(true);
      const requestPayload: ScenarioRequest = {
        ...payload,
        request_id: payload.request_id ?? createScenarioRequestId(),
      };

      try {
        const response = await api.injectScenario(requestPayload);
        const isPartialPending =
          response.data_source === "live_data_and_ai_decision_pending";
        setDecisionEnginePending(isPartialPending);
        setPendingReason(
          isPartialPending
            ? "Live scenario injected and analyzed by AI Engine; Decision Engine financial impact and interventions are pending integration."
            : null
        );
        syncDerivedState(
          response.snapshot,
          response.snapshot.machine_readings,
          response.generated_alerts,
          response.is_mock,
          response.data_source
        );
        const targetAlert =
          response.generated_alerts.find(
            (a) =>
              a.prediction.entity_id === payload.entity_id &&
              a.status === "open"
          ) ??
          response.generated_alerts.find(
            (a) => a.prediction.entity_id === payload.entity_id
          ) ??
          response.generated_alerts[0];
        if (targetAlert) {
          setSelectedAlertId(targetAlert.alert_id);
        }
        setImpactCache({});
        setSimulationCache({});
        setLastUpdated(new Date().toISOString());
        pushToast({
          tone: "success",
          title: "Scenario Injected",
          description: response.message,
        });

        // Refresh KPI totals quickly without blocking scenario completion
        void refreshAll({ silent: true });

        // Independently trigger asynchronous AI recommendation if needed
        if (
          targetAlert &&
          !isPartialPending &&
          !targetAlert.recommendation &&
          targetAlert.interventions.length > 0
        ) {
          void requestRecommendation(targetAlert.alert_id);
        }

        return response;
      } catch (err) {
        if (err instanceof ApiClientError && err.isTimeout) {
          // Synchronize frontend state with backend in case the server completed processing
          await refreshAll({ silent: true });
          throw new ApiClientError({
            message: `${err.message} Frontend synchronized with latest backend plant state to prevent duplicate injection.`,
            status: err.status,
            errorCode: err.errorCode,
            path: err.path,
            details: err.details,
            isTimeout: true,
          });
        }
        throw err;
      } finally {
        scenarioInFlightRef.current = false;
        setScenarioSubmitting(false);
      }
    },
    [pushToast, refreshAll, requestRecommendation, syncDerivedState]
  );

  const loadDecisionDetails = useCallback(async (alertId: string) => {
    setDecisionLoadingMap((prev) => ({ ...prev, [alertId]: true }));
    try {
      const [impactRes, simRes] = await Promise.allSettled([
        api.getAlertImpact(alertId),
        api.simulateInterventions({ alert_id: alertId }),
      ]);

      if (impactRes.status === "fulfilled") {
        setImpactCache((prev) => ({ ...prev, [alertId]: impactRes.value }));
      }
      if (simRes.status === "fulfilled") {
        setSimulationCache((prev) => ({ ...prev, [alertId]: simRes.value }));
      }

      const pendingErr = [impactRes, simRes].find(
        (r): r is PromiseRejectedResult =>
          r.status === "rejected" &&
          r.reason instanceof ApiClientError &&
          r.reason.isModuleNotImplemented
      );
      if (pendingErr) {
        setDecisionEnginePending(true);
        setPendingReason((pendingErr.reason as ApiClientError).message);
      }
    } finally {
      setDecisionLoadingMap((prev) => ({ ...prev, [alertId]: false }));
    }
  }, []);

  const approveSelectedIntervention = useCallback(
    async (
      alertId: string,
      payload: ApproveInterventionRequest
    ): Promise<ApproveInterventionResponse> => {
      const response = await api.approveIntervention(alertId, payload);
      setAlerts((prev) =>
        sortAlertsBySeverity(
          prev.map((a) =>
            a.alert_id === alertId ? { ...a, status: response.new_status } : a
          )
        )
      );
      pushToast({
        tone: "success",
        title: "Simulated Intervention Approved",
        description: response.message,
      });
      void refreshAll({ silent: true });
      return response;
    },
    [pushToast, refreshAll]
  );

  const openAlertInWorkspace = useCallback(
    (alertId: string, tab: WorkspaceTabId = "overview") => {
      setSelectedAlertId(alertId);
      setWorkspaceTab(tab);
      setActivePage("workspace");
    },
    []
  );

  const openAlertInIntelligence = useCallback((alertId: string) => {
    setSelectedAlertId(alertId);
    setWorkspaceTab("evidence");
    setActivePage("workspace");
  }, []);

  const openAlertInDecisionCenter = useCallback((alertId: string) => {
    setSelectedAlertId(alertId);
    setWorkspaceTab("interventions");
    setActivePage("workspace");
  }, []);

  const value = useMemo<CognisContextValue>(
    () => ({
      activePage,
      setActivePage,
      workspaceTab,
      setWorkspaceTab,
      openAlertInWorkspace,
      openAlertInIntelligence,
      openAlertInDecisionCenter,
      health,
      snapshot,
      kpis,
      machines,
      alerts,
      isMockMode,
      dataSource,
      selectedAlertId,
      setSelectedAlertId,
      selectedMachineId,
      setSelectedMachineId,
      sessionHistory,
      impactCache,
      simulationCache,
      recommendationMap,
      decisionLoadingMap,
      loading,
      refreshing,
      scenarioSubmitting,
      pollingEnabled,
      setPollingEnabled,
      lastUpdated,
      connectionStatus,
      error,
      decisionEnginePending,
      pendingReason,
      toasts,
      dismissToast,
      pushToast,
      refreshAll,
      triggerScenario,
      loadDecisionDetails,
      requestRecommendation,
      approveSelectedIntervention,
    }),
    [
      activePage,
      workspaceTab,
      openAlertInWorkspace,
      openAlertInIntelligence,
      openAlertInDecisionCenter,
      health,
      snapshot,
      kpis,
      machines,
      alerts,
      isMockMode,
      dataSource,
      selectedAlertId,
      selectedMachineId,
      sessionHistory,
      impactCache,
      simulationCache,
      recommendationMap,
      decisionLoadingMap,
      loading,
      refreshing,
      scenarioSubmitting,
      pollingEnabled,
      lastUpdated,
      connectionStatus,
      error,
      decisionEnginePending,
      pendingReason,
      toasts,
      dismissToast,
      pushToast,
      refreshAll,
      triggerScenario,
      loadDecisionDetails,
      requestRecommendation,
      approveSelectedIntervention,
    ]
  );

  return (
    <CognisContext.Provider value={value}>{children}</CognisContext.Provider>
  );
}

export function useCognis(): CognisContextValue {
  const ctx = useContext(CognisContext);
  if (!ctx) {
    throw new Error("useCognis must be used inside CognisProvider");
  }
  return ctx;
}
