import { useState, useEffect } from 'react'
import { LineChart, Line, AreaChart, Area, BarChart, Bar, PieChart, Pie, Cell, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts'
import { Activity, TrendingUp, DollarSign, AlertTriangle, Factory, Zap } from 'lucide-react'
import StatCard from '../components/ui/StatCard'
import { Card, CardHeader, CardTitle, CardContent } from '../components/ui/Card'
import Loading from '../components/ui/Loading'
import { getDashboardData, getAlerts, getProductionEfficiencyTrend, getMachineHealthTrend, getRiskDistribution } from '../services/api'
import { formatCurrency, formatNumber, formatPercentage, getHealthColor } from '../lib/utils'
import type { TrendDataPoint, RiskDistribution } from '../services/api.types'

export default function Overview() {
  const [loading, setLoading] = useState(true)
  const [dashboardData, setDashboardData] = useState<any>(null)
  const [alerts, setAlerts] = useState<any[]>([])
  const [efficiencyTrend, setEfficiencyTrend] = useState<TrendDataPoint[]>([])
  const [healthTrend, setHealthTrend] = useState<TrendDataPoint[]>([])
  const [riskDistribution, setRiskDistribution] = useState<RiskDistribution[]>([])

  useEffect(() => {
    loadData()
  }, [])

  const loadData = async () => {
    try {
      const [data, alertsData, effTrend, hlthTrend, riskDist] = await Promise.all([
        getDashboardData(),
        getAlerts({ status: 'active' }),
        // Import mock data for trends since API doesn't have these endpoints yet
        import('../services/mock-data').then(m => m.getProductionEfficiencyTrend()),
        import('../services/mock-data').then(m => m.getMachineHealthTrend()),
        import('../services/mock-data').then(m => m.getRiskDistribution()),
      ])
      setDashboardData(data)
      setAlerts(alertsData)
      setEfficiencyTrend(effTrend)
      setHealthTrend(hlthTrend)
      setRiskDistribution(riskDist)
    } catch (error) {
      console.error('Error loading dashboard data:', error)
    } finally {
      setLoading(false)
    }
  }

  if (loading) return <Loading />

  const COLORS = ['#ef4444', '#f59e0b', '#3b82f6', '#10b981']

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-white">Overview Dashboard</h1>
        <p className="text-gray-400 mt-1">Real-time production monitoring and risk assessment</p>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Production Lines"
          value={dashboardData.totalProductionLines}
          icon={Factory}
        />
        <StatCard
          title="Active Machines"
          value={dashboardData.activeMachines}
          icon={Activity}
        />
        <StatCard
          title="Machine Health"
          value={formatPercentage(dashboardData.machineHealthPercentage)}
          icon={Zap}
          trend={{ value: 2.5, isPositive: true }}
        />
        <StatCard
          title="Active Disruptions"
          value={dashboardData.activeDisruptions}
          icon={AlertTriangle}
          trend={{ value: 15, isPositive: false }}
        />
      </div>

      {/* Financial Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <StatCard
          title="Expected Financial Loss"
          value={formatCurrency(dashboardData.expectedFinancialLoss)}
          icon={DollarSign}
          trend={{ value: 8, isPositive: false }}
        />
        <StatCard
          title="Estimated Savings"
          value={formatCurrency(dashboardData.estimatedSavings)}
          icon={TrendingUp}
          trend={{ value: 22, isPositive: true }}
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Production Efficiency Trend */}
        <Card>
          <CardHeader>
            <CardTitle>Production Efficiency Trend</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={250}>
              <AreaChart data={efficiencyTrend}>
                <defs>
                  <linearGradient id="colorEfficiency" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.3}/>
                    <stop offset="95%" stopColor="#06b6d4" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis 
                  dataKey="timestamp" 
                  stroke="#64748b"
                  fontSize={12}
                  tickFormatter={(value) => new Date(value).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}
                />
                <YAxis stroke="#64748b" fontSize={12} domain={[80, 100]} />
                <Tooltip 
                  contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: '8px' }}
                  labelStyle={{ color: '#94a3b8' }}
                  itemStyle={{ color: '#e2e8f0' }}
                />
                <Area 
                  type="monotone" 
                  dataKey="value" 
                  stroke="#06b6d4" 
                  strokeWidth={2}
                  fillOpacity={1}
                  fill="url(#colorEfficiency)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        {/* Machine Health Trend */}
        <Card>
          <CardHeader>
            <CardTitle>Machine Health Trend</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={250}>
              <LineChart data={healthTrend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis 
                  dataKey="timestamp" 
                  stroke="#64748b"
                  fontSize={12}
                  tickFormatter={(value) => new Date(value).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}
                />
                <YAxis stroke="#64748b" fontSize={12} domain={[80, 100]} />
                <Tooltip 
                  contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: '8px' }}
                  labelStyle={{ color: '#94a3b8' }}
                  itemStyle={{ color: '#e2e8f0' }}
                />
                <Line 
                  type="monotone" 
                  dataKey="value" 
                  stroke="#10b981" 
                  strokeWidth={2}
                  dot={{ fill: '#10b981', strokeWidth: 2, r: 4 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {/* Production Line Status & Risk Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Production Line Status */}
        <Card>
          <CardHeader>
            <CardTitle>Production Line Status</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              {dashboardData.productionLineStatus.map((line: any) => (
                <div key={line.id} className="flex items-center justify-between p-3 bg-navy-800 rounded-lg">
                  <div className="flex items-center gap-3">
                    <div 
                      className={`w-3 h-3 rounded-full ${
                        line.status === 'operational' ? 'bg-green-500' :
                        line.status === 'degraded' ? 'bg-amber-500' : 'bg-red-500'
                      }`}
                    />
                    <div>
                      <p className="text-sm font-medium text-white">{line.name}</p>
                      <p className="text-xs text-gray-400">{line.machines} machines</p>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-medium text-white">{formatPercentage(line.efficiency)}</p>
                    <p className="text-xs text-gray-400 capitalize">{line.status}</p>
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        {/* Risk Distribution */}
        <Card>
          <CardHeader>
            <CardTitle>Risk Distribution</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={250}>
              <PieChart>
                <Pie
                  data={riskDistribution}
                  cx="50%"
                  cy="50%"
                  innerRadius={60}
                  outerRadius={100}
                  paddingAngle={5}
                  dataKey="count"
                >
                  {riskDistribution.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip 
                  contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: '8px' }}
                  labelStyle={{ color: '#94a3b8' }}
                  itemStyle={{ color: '#e2e8f0' }}
                />
                <Legend 
                  verticalAlign="bottom" 
                  height={36}
                  formatter={(value) => <span style={{ color: '#94a3b8' }}>{value}</span>}
                />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {/* Recent Alerts */}
      <Card>
        <CardHeader>
          <CardTitle>Recent Operational Alerts</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {alerts.slice(0, 5).map((alert) => (
              <div key={alert.id} className="flex items-center justify-between p-4 bg-navy-800 rounded-lg border border-navy-700">
                <div className="flex items-center gap-4">
                  <div className={`px-3 py-1 rounded-full text-xs font-medium border ${getRiskColor(alert.riskLevel)}`}>
                    {alert.riskLevel}
                  </div>
                  <div>
                    <p className="text-sm font-medium text-white">
                      {alert.type.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())}
                    </p>
                    <p className="text-xs text-gray-400">
                      {alert.machineId ? `Machine ${alert.machineId}` : `Line ${alert.productionLineId}`} • {formatPercentage(alert.probability)} probability
                    </p>
                  </div>
                </div>
                <div className="text-right">
                  <p className="text-xs text-gray-400">
                    {new Date(alert.predictedTime).toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
