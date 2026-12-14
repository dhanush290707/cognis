import { ToastContainer } from "./components/common/ToastContainer";
import { TopNav } from "./components/layout/TopNav";
import { CognisProvider, useCognis } from "./hooks/useCognisStore";
import { DashboardPage } from "./pages/DashboardPage";
import { PlantMonitoringPage } from "./pages/PlantMonitoringPage";
import { SimulationLabPage } from "./pages/SimulationLabPage";
import { SystemInformationPage } from "./pages/SystemInformationPage";
import { WorkspacePage } from "./pages/WorkspacePage";

function CognisShell() {
  const {
    activePage,
    setActivePage,
    alerts,
    isMockMode,
    dataSource,
    lastUpdated,
    connectionStatus,
    refreshing,
    pollingEnabled,
    setPollingEnabled,
    refreshAll,
    toasts,
    dismissToast,
  } = useCognis();

  const openAlerts = alerts.filter(
    (a) => a.status === "open" || a.status === "acknowledged"
  );
  const criticalCount = openAlerts.filter(
    (a) => a.prediction.risk_level === "critical"
  ).length;

  return (
    <div className="flex min-h-screen flex-col bg-[#F5F7FA] text-[#10243A]">
      <a
        href="#main-content"
        className="visually-hidden rounded-lg bg-[#0D9488] px-3 py-2 text-xs font-semibold text-white focus:fixed focus:top-3 focus:left-3 focus:z-50"
      >
        Skip to main content
      </a>

      <TopNav
        activePage={activePage}
        onSelectPage={setActivePage}
        openAlertsCount={openAlerts.length}
        criticalCount={criticalCount}
        isMockMode={isMockMode}
        dataSource={dataSource}
        lastUpdated={lastUpdated}
        connectionStatus={connectionStatus}
        refreshing={refreshing}
        pollingEnabled={pollingEnabled}
        onTogglePolling={setPollingEnabled}
        onManualRefresh={() => void refreshAll()}
      />

      <main
        id="main-content"
        tabIndex={-1}
        className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8"
      >
        {activePage === "overview" ? <DashboardPage /> : null}
        {activePage === "monitoring" ? <PlantMonitoringPage /> : null}
        {activePage === "workspace" ? <WorkspacePage /> : null}
        {activePage === "simulation" ? <SimulationLabPage /> : null}
        {activePage === "system" ? <SystemInformationPage /> : null}
      </main>

      <ToastContainer toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}

export function App() {
  return (
    <CognisProvider>
      <CognisShell />
    </CognisProvider>
  );
}

export default App;
