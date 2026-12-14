/**
 * Custom React hook for fetching and polling dashboard state from FastAPI or mock provider.
 * Owned by: Member 5 — Frontend.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../services/api";
import type { DashboardResponse } from "../types";

export const DEFAULT_POLL_INTERVAL_MS = 15000;

export interface UseDashboardDataResult {
  data: DashboardResponse | null;
  loading: boolean;
  error: string | null;
  lastUpdated: Date | null;
  pollingEnabled: boolean;
  setPollingEnabled: (enabled: boolean) => void;
  refresh: (options?: { silent?: boolean }) => Promise<void>;
}

export function useDashboardData(
  pollIntervalMs: number = DEFAULT_POLL_INTERVAL_MS
): UseDashboardDataResult {
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [pollingEnabled, setPollingEnabled] = useState<boolean>(true);
  const inFlightRef = useRef<boolean>(false);

  const refresh = useCallback(async (options?: { silent?: boolean }) => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    const silent = options?.silent ?? false;
    if (!silent) {
      setLoading(true);
    }
    setError(null);
    try {
      const response = await api.getDashboard();
      setData(response);
      setLastUpdated(new Date());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    } finally {
      inFlightRef.current = false;
      if (!silent) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (!pollingEnabled || pollIntervalMs <= 0) return;
    const timer = window.setInterval(() => {
      void refresh({ silent: true });
    }, pollIntervalMs);
    return () => {
      window.clearInterval(timer);
    };
  }, [pollingEnabled, pollIntervalMs, refresh]);

  return {
    data,
    loading,
    error,
    lastUpdated,
    pollingEnabled,
    setPollingEnabled,
    refresh,
  };
}
