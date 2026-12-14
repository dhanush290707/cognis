import { useState, useEffect } from 'react'
import { DollarSign, Clock, Package, AlertCircle, TrendingDown } from 'lucide-react'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts'
import Button from '../components/ui/Button'
import Card from '../components/ui/Card'
import Loading from '../components/ui/Loading'
import { getAlerts, getAlertImpact } from '../services/api'
import { formatCurrency, formatNumber, getRiskColor } from '../lib/utils'
import type { Alert, AlertImpact } from '../services/api.types'

export default function BusinessImpact() {
  const [loading, setLoading] = useState(true)
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [selectedAlert, setSelectedAlert] = useState<Alert | null>(null)
  const [impact, setImpact] = useState<AlertImpact | null>(null)
  const [loadingImpact, setLoadingImpact] = useState(false)

  useEffect(() => {
    loadAlerts()
  }, [])

  const loadAlerts = async () => {
    try {
      const data = await getAlerts({ status: 'active' })
      setAlerts(data)
      if (data.length > 0) {
        setSelectedAlert(data[0])
        loadImpact(data[0].id)
      }
    } catch (error) {
      console.error('Error loading alerts:', error)
    } finally {
      setLoading(false)
    }
  }

  const loadImpact = async (alertId: string) => {
    setLoadingImpact(true)
    try {
      const data = await getAlertImpact(alertId)
      setImpact(data)
    } catch (error) {
      console.error('Error loading impact:', error)
    } finally {
      setLoadingImpact(false)
    }
  }

  const handleAlertSelect = (alert: Alert) => {
    setSelectedAlert(alert)
    loadImpact(alert.id)
  }

  if (loading) return <Loading />

  const chartData = impact?.cascadingEffects.map(effect => ({
    name: effect.description.substring(0, 30) + '...',
    delay: effect.estimatedDelay,
  })) || []

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-white">Business Impact Analysis</h1>
        <p className="text-gray-400 mt-1">Financial and operational impact of potential disruptions</p>
      </div>

      {/* Alert Selection */}
      <Card>
        <div className="mb-4">
          <label className="block text-sm font-medium text-gray-400 mb-2">Select Alert to Analyze</label>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {alerts.map((alert) => (
              <button
                key={alert.id}
                onClick={() => handleAlertSelect(alert)}
                className={`p-4 rounded-lg border text-left transition-all ${
                  selectedAlert?.id === alert.id
                    ? 'bg-cyan-500/10 border-cyan-500'
                    : 'bg-navy-800 border-navy-700 hover:border-navy-600'
                }`}
              >
                <div className="flex items-center justify-between mb-2">
                  <span className={`px-2 py-0.5 rounded-full text-xs font-medium border ${getRiskColor(alert.riskLevel)}`}>
                    {alert.riskLevel}
                  </span>
                  <span className="text-xs text-gray-400">{formatPercentage(alert.probability)}</span>
                </div>
                <p className="text-sm font-medium text-white">
                  {alert.type.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())}
                </p>
                <p className="text-xs text-gray-400 mt-1">
                  {alert.machineId ? `Machine ${alert.machineId}` : `Line ${alert.productionLineId}`}
                </p>
              </button>
            ))}
          </div>
        </div>
      </Card>

      {selectedAlert && (
        <>
          {/* Impact Metrics */}
          {loadingImpact ? (
            <Loading message="Loading impact analysis..." />
          ) : impact ? (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <Card className="p-4">
                  <div className="flex items-center gap-3">
                    <div className="p-2 bg-red-500/10 rounded-lg">
                      <DollarSign className="w-5 h-5 text-red-400" />
                    </div>
                    <div>
                      <p className="text-sm text-gray-400">Expected Loss</p>
                      <p className="text-xl font-bold text-white">{formatCurrency(impact.expectedFinancialLoss)}</p>
                    </div>
                  </div>
                </Card>
                <Card className="p-4">
                  <div className="flex items-center gap-3">
                    <div className="p-2 bg-amber-500/10 rounded-lg">
                      <Clock className="w-5 h-5 text-amber-400" />
                    </div>
                    <div>
                      <p className="text-sm text-gray-400">Downtime</p>
                      <p className="text-xl font-bold text-white">{impact.potentialDowntime}h</p>
                    </div>
                  </div>
                </Card>
                <Card className="p-4">
                  <div className="flex items-center gap-3">
                    <div className="p-2 bg-blue-500/10 rounded-lg">
                      <Package className="w-5 h-5 text-blue-400" />
                    </div>
                    <div>
                      <p className="text-sm text-gray-400">Affected Orders</p>
                      <p className="text-xl font-bold text-white">{impact.affectedCustomerOrders.length}</p>
                    </div>
                  </div>
                </Card>
                <Card className="p-4">
                  <div className="flex items-center gap-3">
                    <div className="p-2 bg-purple-500/10 rounded-lg">
                      <AlertCircle className="w-5 h-5 text-purple-400" />
                    </div>
                    <div>
                      <p className="text-sm text-gray-400">Risk Priority</p>
                      <p className="text-xl font-bold text-white">#{impact.riskPriority}</p>
                    </div>
                  </div>
                </Card>
              </div>

              {/* Affected Areas */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <Card>
                  <h3 className="text-lg font-semibold text-white mb-4">Affected Production Lines</h3>
                  <div className="space-y-2">
                    {impact.affectedProductionLines.map((line) => (
                      <div key={line} className="flex items-center gap-2 p-3 bg-navy-800 rounded-lg">
                        <TrendingDown className="w-4 h-4 text-red-400" />
                        <span className="text-sm text-white">{line}</span>
                      </div>
                    ))}
                  </div>
                </Card>

                <Card>
                  <h3 className="text-lg font-semibold text-white mb-4">Affected Customer Orders</h3>
                  <div className="space-y-2">
                    {impact.affectedCustomerOrders.map((order) => (
                      <div key={order} className="flex items-center gap-2 p-3 bg-navy-800 rounded-lg">
                        <Package className="w-4 h-4 text-blue-400" />
                        <span className="text-sm text-white">{order}</span>
                      </div>
                    ))}
                  </div>
                </Card>
              </div>

              <Card>
                <h3 className="text-lg font-semibold text-white mb-4">Inventory Impact</h3>
                <div className="flex flex-wrap gap-2">
                  {impact.inventoryImpact.map((item) => (
                    <span key={item} className="px-3 py-1 bg-navy-800 border border-navy-700 rounded-full text-sm text-gray-300">
                      {item}
                    </span>
                  ))}
                </div>
              </Card>

              {/* Cascading Effects Chart */}
              <Card>
                <h3 className="text-lg font-semibold text-white mb-4">Cascading Effects</h3>
                <ResponsiveContainer width="100%" height={300}>
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis 
                      dataKey="name" 
                      stroke="#64748b"
                      fontSize={12}
                      tickFormatter={(value) => value}
                    />
                    <YAxis 
                      stroke="#64748b" 
                      fontSize={12}
                      label={{ value: 'Hours', angle: -90, position: 'insideLeft', fill: '#64748b' }}
                    />
                    <Tooltip 
                      contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: '8px' }}
                      labelStyle={{ color: '#94a3b8' }}
                      itemStyle={{ color: '#e2e8f0' }}
                    />
                    <Legend formatter={() => <span style={{ color: '#94a3b8' }}>Estimated Delay (hours)</span>} />
                    <Bar dataKey="delay" fill="#ef4444" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </Card>

              {/* Detailed Cascading Effects */}
              <Card>
                <h3 className="text-lg font-semibold text-white mb-4">Detailed Cascading Effects</h3>
                <div className="space-y-3">
                  {impact.cascadingEffects.map((effect) => (
                    <div key={effect.id} className="p-4 bg-navy-800 rounded-lg border border-navy-700">
                      <div className="flex items-start justify-between mb-2">
                        <p className="text-sm text-white flex-1">{effect.description}</p>
                        <span className={`px-2 py-0.5 rounded-full text-xs font-medium border ${getRiskColor(effect.severity)}`}>
                          {effect.severity}
                        </span>
                      </div>
                      <p className="text-xs text-gray-400">Estimated delay: {effect.estimatedDelay} hours</p>
                    </div>
                  ))}
                </div>
              </Card>
            </>
          ) : (
            <Card>
              <div className="text-center py-12">
                <p className="text-gray-400">No impact data available for this alert</p>
              </div>
            </Card>
          )}
        </>
      )}
    </div>
  )
}
