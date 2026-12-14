import { Activity, RefreshCw } from "lucide-react";
import { USE_MOCK_DATA } from "../services/api";

interface HeaderProps {
  isMockResponse?: boolean;
  onRefresh: () => void;
  loading?: boolean;
}

export function Header({
  isMockResponse = USE_MOCK_DATA,
  onRefresh,
  loading = false,
}: HeaderProps) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 bg-slate-900/80 px-6 py-4">
      <div className="flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400">
          <Activity className="h-5 w-5" aria-hidden="true" />
        </div>
        <div>
          <p className="text-base font-semibold tracking-tight text-white">
            PlantPulse AI
          </p>
          <p className="text-xs text-slate-400">
            Manufacturing Disruption Early Warning &amp; Decision Support
          </p>
        </div>
      </div>

      <div className="flex items-center gap-3">
        <span
          className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-medium ${
            isMockResponse
              ? "border-amber-500/40 bg-amber-500/10 text-amber-300"
              : "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
          }`}
        >
          {isMockResponse ? "Mock Data Mode" : "Live Backend Mode"}
        </span>

        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="inline-flex min-h-9 items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-sm font-medium text-slate-100 transition hover:bg-slate-700 disabled:opacity-50"
        >
          <RefreshCw
            className={`h-4 w-4 ${loading ? "animate-spin" : ""}`}
            aria-hidden="true"
          />
          <span>Refresh</span>
        </button>
      </div>
    </header>
  );
}
