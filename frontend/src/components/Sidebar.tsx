import {
  AlertTriangle,
  Cpu,
  GitBranch,
  LayoutDashboard,
  Sliders,
  Sparkles,
} from "lucide-react";

export type NavSection =
  | "overview"
  | "machines"
  | "alerts"
  | "impact"
  | "what-if"
  | "ai-advice";

interface SidebarProps {
  activeSection: NavSection;
  onSelectSection: (section: NavSection) => void;
}

const NAV_ITEMS: Array<{
  id: NavSection;
  label: string;
  icon: typeof LayoutDashboard;
}> = [
  { id: "overview", label: "Dashboard Overview", icon: LayoutDashboard },
  { id: "machines", label: "Machine Health", icon: Cpu },
  { id: "alerts", label: "Disruption Alerts", icon: AlertTriangle },
  { id: "impact", label: "Cascading Impact", icon: GitBranch },
  { id: "what-if", label: "What-If Simulator", icon: Sliders },
  { id: "ai-advice", label: "AI Recommendations", icon: Sparkles },
];

export function Sidebar({ activeSection, onSelectSection }: SidebarProps) {
  return (
    <aside className="w-full border-b border-slate-800 bg-slate-900/50 p-4 lg:w-64 lg:shrink-0 lg:border-r lg:border-b-0">
      <nav aria-label="Primary">
        <ul className="space-y-1">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const isActive = activeSection === id;
            return (
              <li key={id}>
                <button
                  type="button"
                  onClick={() => onSelectSection(id)}
                  aria-current={isActive ? "page" : undefined}
                  className={`flex min-h-10 w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm font-medium transition ${
                    isActive
                      ? "bg-sky-500/15 text-sky-300"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{label}</span>
                </button>
              </li>
            );
          })}
        </ul>
      </nav>
    </aside>
  );
}
