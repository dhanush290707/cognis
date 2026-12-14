import {
  Activity,
  Cpu,
  FlaskConical,
  Info,
  Layers,
  LayoutDashboard,
  RefreshCw,
} from "lucide-react";
import type { ConnectionStatus } from "../../hooks/useCognisStore";
import type { PageId } from "../../types";
import { formatShortTime } from "../../utils/formatters";

export const NAV_ITEMS: Array<{
  id: PageId;
  label: string;
  icon: typeof LayoutDashboard;
}> = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "monitoring", label: "Plant Monitoring", icon: Cpu },
  { id: "workspace", label: "Workspace", icon: Layers },
  { id: "simulation", label: "Simulation Lab", icon: FlaskConical },
  { id: "system", label: "System Information", icon: Info },
];

interface TopNavProps {
  activePage: PageId;
  onSelectPage: (page: PageId) => void;
  openAlertsCount: number;
  criticalCount: number;
  isMockMode: boolean;
  dataSource: string;
  lastUpdated: string | null;
  connectionStatus: ConnectionStatus;
  refreshing: boolean;
  pollingEnabled: boolean;
  onTogglePolling: (enabled: boolean) => void;
  onManualRefresh: () => void;
}

export function TopNav({
  activePage,
  onSelectPage,
  openAlertsCount,
  criticalCount,
  isMockMode,
  dataSource,
  lastUpdated,
  connectionStatus,
  refreshing,
  pollingEnabled,
  onTogglePolling,
  onManualRefresh,
}: TopNavProps) {
  const connDot =
    connectionStatus === "connected"
      ? "bg-emerald-500"
      : connectionStatus === "degraded"
        ? "bg-amber-500"
        : "bg-red-500";

  const connLabel =
    connectionStatus === "connected"
      ? "Connected"
      : connectionStatus === "degraded"
        ? "Decision Pending"
        : "Offline";

  return (
    <header className="sticky top-0 z-30 border-b border-[#E2E8F0] bg-white">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-2.5 sm:px-6 lg:px-8">
        {/* Left: Brand & Primary Navigation */}
        <div className="flex flex-wrap items-center gap-6">
          <button
            type="button"
            onClick={() => onSelectPage("overview")}
            className="flex items-center gap-2.5 text-left"
          >
            <span
              className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#10243A] text-white"
              aria-hidden="true"
            >
              <Activity className="h-4 w-4 text-[#2DD4BF]" />
            </span>
            <span className="flex flex-col">
              <span className="text-sm font-semibold tracking-tight text-[#10243A]">
                Cognis
              </span>
              <span className="text-[11px] leading-none text-[#64748B]">
                Predict. Understand. Act.
              </span>
            </span>
          </button>

          <nav aria-label="Primary" className="flex flex-wrap items-center gap-1">
            {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
              const active = activePage === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => onSelectPage(id)}
                  aria-current={active ? "page" : undefined}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition whitespace-nowrap ${
                    active
                      ? "bg-[#10243A] text-white"
                      : "text-[#64748B] hover:bg-slate-100 hover:text-[#10243A]"
                  }`}
                >
                  <Icon
                    className={`h-3.5 w-3.5 ${active ? "text-[#2DD4BF]" : "text-[#64748B]"}`}
                    aria-hidden="true"
                  />
                  <span>{label}</span>
                  {id === "workspace" && openAlertsCount > 0 ? (
                    <span
                      className={`ml-0.5 rounded-full px-1.5 py-0.25 text-[10px] font-semibold ${
                        criticalCount > 0
                          ? "bg-red-100 text-red-700"
                          : active
                            ? "bg-white/20 text-white"
                            : "bg-slate-200 text-[#10243A]"
                      }`}
                    >
                      {openAlertsCount}
                    </span>
                  ) : null}
                </button>
              );
            })}
          </nav>
        </div>

        {/* Right: Connectivity, Mode, Auto-Poll & Manual Refresh */}
        <div className="flex flex-wrap items-center gap-2">
          <span
            className="inline-flex items-center gap-1.5 rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1 text-xs font-medium text-[#10243A]"
            title={
              lastUpdated
                ? `Last synced at ${formatShortTime(lastUpdated)} · Source: ${dataSource}`
                : `Source: ${dataSource}`
            }
          >
            <span className={`h-2 w-2 rounded-full ${connDot}`} aria-hidden="true" />
            <span>{connLabel}</span>
          </span>

          <span
            className={`inline-flex items-center rounded-full border px-2.5 py-1 text-xs font-medium ${
              isMockMode
                ? "border-amber-200 bg-amber-50 text-amber-800"
                : "border-teal-200 bg-teal-50 text-[#0F766E]"
            }`}
            title={`Backend data source: ${dataSource}`}
          >
            {isMockMode ? "Mock Adapter" : "Live Simulation"}
          </span>

          <button
            type="button"
            onClick={() => onTogglePolling(!pollingEnabled)}
            aria-pressed={pollingEnabled}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
              pollingEnabled
                ? "border-teal-200 bg-teal-50 text-[#0F766E]"
                : "border-[#E2E8F0] bg-white text-[#64748B] hover:bg-slate-50 hover:text-[#10243A]"
            }`}
            title="Toggle automatic 15-second telemetry polling"
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                pollingEnabled ? "bg-[#0D9488]" : "bg-[#94A3B8]"
              }`}
              aria-hidden="true"
            />
            <span>{pollingEnabled ? "Auto-Poll" : "Manual"}</span>
          </button>

          <button
            type="button"
            onClick={onManualRefresh}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1 text-xs font-medium text-[#10243A] transition hover:bg-slate-50 disabled:opacity-50"
            title={lastUpdated ? `Last updated ${formatShortTime(lastUpdated)}` : "Refresh data"}
          >
            <RefreshCw
              className={`h-3.5 w-3.5 text-[#64748B] ${refreshing ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
            <span>{refreshing ? "Syncing" : "Refresh"}</span>
          </button>
        </div>
      </div>
    </header>
  );
}
