import { Link, useLocation } from 'react-router-dom'
import { 
  LayoutDashboard, 
  AlertTriangle, 
  Brain, 
  TrendingUp, 
  GitCompare, 
  Network, 
  Bell,
  Zap,
  Menu,
  X
} from 'lucide-react'
import { useState } from 'react'
import { DEMO_MODE } from '../services/api'

const navigation = [
  { name: 'Overview', href: '/', icon: LayoutDashboard },
  { name: 'Disruptions', href: '/disruptions', icon: AlertTriangle },
  { name: 'AI Insights', href: '/ai-insights', icon: Brain },
  { name: 'Business Impact', href: '/business-impact', icon: TrendingUp },
  { name: 'What-If Simulator', href: '/what-if', icon: GitCompare },
  { name: 'Dependency Graph', href: '/dependency-graph', icon: Network },
  { name: 'Alert Management', href: '/alerts', icon: Bell },
]

interface LayoutProps {
  children: React.ReactNode
}

export default function Layout({ children }: LayoutProps) {
  const location = useLocation()
  const [sidebarOpen, setSidebarOpen] = useState(false)

  return (
    <div className="min-h-screen bg-navy-950 flex">
      {/* Mobile sidebar backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-50 w-64 bg-navy-900 border-r border-navy-700 transform transition-transform duration-200 ease-in-out lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex flex-col h-full">
          {/* Logo */}
          <div className="flex items-center justify-between h-16 px-6 border-b border-navy-700">
            <div className="flex items-center gap-2">
              <Zap className="w-8 h-8 text-cyan-400" />
              <div>
                <h1 className="text-lg font-bold text-white">PlantPulse AI</h1>
                <p className="text-xs text-gray-400">Predict. Prevent. Preserve.</p>
              </div>
            </div>
            <button
              onClick={() => setSidebarOpen(false)}
              className="lg:hidden text-gray-400 hover:text-white"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Navigation */}
          <nav className="flex-1 px-4 py-6 space-y-1 overflow-y-auto">
            {navigation.map((item) => {
              const isActive = location.pathname === item.href
              const Icon = item.icon
              return (
                <Link
                  key={item.name}
                  to={item.href}
                  onClick={() => setSidebarOpen(false)}
                  className={`flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-cyan-500/10 text-cyan-400 border border-cyan-500/20'
                      : 'text-gray-300 hover:bg-navy-800 hover:text-white'
                  }`}
                >
                  <Icon className="w-5 h-5" />
                  {item.name}
                </Link>
              )
            })}
          </nav>

          {/* Demo Mode Indicator */}
          {DEMO_MODE && (
            <div className="px-4 pb-4">
              <div className="bg-amber-500/10 border border-amber-500/20 rounded-lg p-3">
                <div className="flex items-center gap-2">
                  <div className="w-2 h-2 bg-amber-500 rounded-full animate-pulse" />
                  <span className="text-xs font-medium text-amber-400">DEMO MODE</span>
                </div>
                <p className="text-xs text-amber-300/70 mt-1">
                  Using mock data for demonstration
                </p>
              </div>
            </div>
          )}
        </div>
      </aside>

      {/* Main content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top bar */}
        <header className="h-16 bg-navy-900 border-b border-navy-700 flex items-center justify-between px-6">
          <button
            onClick={() => setSidebarOpen(true)}
            className="lg:hidden text-gray-400 hover:text-white"
          >
            <Menu className="w-6 h-6" />
          </button>
          <div className="flex-1 lg:hidden" />
          <div className="flex items-center gap-4">
            <div className="hidden sm:flex items-center gap-2 text-sm text-gray-400">
              <span className="w-2 h-2 bg-green-500 rounded-full" />
              <span>System Operational</span>
            </div>
            <div className="w-8 h-8 bg-navy-800 rounded-full flex items-center justify-center">
              <span className="text-sm font-medium text-gray-300">JD</span>
            </div>
          </div>
        </header>

        {/* Page content */}
        <main className="flex-1 overflow-auto p-6 scrollbar-thin">
          {children}
        </main>
      </div>
    </div>
  )
}
