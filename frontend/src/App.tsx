import { useState } from "react";
import { Header, Sidebar } from "./components";
import type { NavSection } from "./components";
import { useDashboardData } from "./hooks/useDashboardData";
import { DashboardPage } from "./pages/DashboardPage";

export function App() {
  const [activeSection, setActiveSection] = useState<NavSection>("overview");
  const { data, loading, error, refresh } = useDashboardData();

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <a
        href="#page-title"
        className="visually-hidden rounded-md bg-sky-500 px-3 py-2 text-sm font-medium text-slate-950 focus:fixed focus:top-3 focus:left-3 focus:z-50"
      >
        Skip to main content
      </a>

      <Header
        isMockResponse={data?.is_mock}
        onRefresh={() => {
          void refresh();
        }}
        loading={loading}
      />

      <div className="flex flex-col lg:flex-row">
        <Sidebar
          activeSection={activeSection}
          onSelectSection={setActiveSection}
        />

        <main id="main-content" className="flex-1 p-6">
          <DashboardPage
            activeSection={activeSection}
            data={data}
            loading={loading}
            error={error}
            onRefresh={refresh}
          />
        </main>
      </div>
    </div>
  );
}

export default App;
