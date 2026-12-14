import { useState, useEffect } from 'react'
import { Filter, ChevronDown } from 'lucide-react'
import Button from '../components/ui/Button'
import Card from '../components/ui/Card'
import Loading from '../components/ui/Loading'
import { getAlerts } from '../services/api'
import { getRiskColor, formatPercentage } from '../lib/utils'
import type { Alert } from '../services/api.types'

export default function Disruptions() {
  const [loading, setLoading] = useState(true)
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [filters, setFilters] = useState({
    type: '',
    riskLevel: '',
    status: '',
  })
  const [showFilters, setShowFilters] = useState(false)

  useEffect(() => {
    loadAlerts()
  }, [filters])

  const loadAlerts = async () => {
    try {
      const data = await getAlerts(
        Object.fromEntries(
          Object.entries(filters).filter(([_, v]) => v !== '')
        ) as any
      )
      setAlerts(data)
    } catch (error) {
      console.error('Error loading alerts:', error)
    } finally {
      setLoading(false)
    }
  }

  const resetFilters = () => {
    setFilters({ type: '', riskLevel: '', status: '' })
  }

  if (loading) return <Loading />

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Disruption Monitoring</h1>
          <p className="text-gray-400 mt-1">Real-time disruption predictions and risk assessment</p>
        </div>
        <Button
          variant="secondary"
          onClick={() => setShowFilters(!showFilters)}
          className="flex items-center gap-2"
        >
          <Filter className="w-4 h-4" />
          Filters
          <ChevronDown className={`w-4 h-4 transition-transform ${showFilters ? 'rotate-180' : ''}`} />
        </Button>
      </div>

      {/* Filters */}
      {showFilters && (
        <Card>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-400 mb-2">Disruption Type</label>
              <select
                value={filters.type}
                onChange={(e) => setFilters({ ...filters, type: e.target.value })}
                className="w-full px-3 py-2 bg-navy-800 border border-navy-700 rounded-lg text-white text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
              >
                <option value="">All Types</option>
                <option value="machine_failure">Machine Failure</option>
                <option value="material_shortage">Material Shortage</option>
                <option value="workforce_issue">Workforce Issue</option>
                <option value="quality_deviation">Quality Deviation</option>
                <option value="demand_fluctuation">Demand Fluctuation</option>
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-400 mb-2">Risk Level</label>
              <select
                value={filters.riskLevel}
                onChange={(e) => setFilters({ ...filters, riskLevel: e.target.value })}
                className="w-full px-3 py-2 bg-navy-800 border border-navy-700 rounded-lg text-white text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
              >
                <option value="">All Levels</option>
                <option value="Critical">Critical</option>
                <option value="High">High</option>
                <option value="Medium">Medium</option>
                <option value="Low">Low</option>
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-400 mb-2">Status</label>
              <select
                value={filters.status}
                onChange={(e) => setFilters({ ...filters, status: e.target.value })}
                className="w-full px-3 py-2 bg-navy-800 border border-navy-700 rounded-lg text-white text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
              >
                <option value="">All Status</option>
                <option value="active">Active</option>
                <option value="acknowledged">Acknowledged</option>
                <option value="resolved">Resolved</option>
              </select>
            </div>
          </div>
          <div className="mt-4 flex justify-end">
            <Button variant="ghost" onClick={resetFilters}>
              Reset Filters
            </Button>
          </div>
        </Card>
      )}

      {/* Stats */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <Card className="p-4">
          <p className="text-sm text-gray-400">Total Alerts</p>
          <p className="text-2xl font-bold text-white mt-1">{alerts.length}</p>
        </Card>
        <Card className="p-4">
          <p className="text-sm text-gray-400">Critical</p>
          <p className="text-2xl font-bold text-red-400 mt-1">
            {alerts.filter(a => a.riskLevel === 'Critical').length}
          </p>
        </Card>
        <Card className="p-4">
          <p className="text-sm text-gray-400">High Risk</p>
          <p className="text-2xl font-bold text-amber-400 mt-1">
            {alerts.filter(a => a.riskLevel === 'High').length}
          </p>
        </Card>
        <Card className="p-4">
          <p className="text-sm text-gray-400">Active</p>
          <p className="text-2xl font-bold text-cyan-400 mt-1">
            {alerts.filter(a => a.status === 'active').length}
          </p>
        </Card>
      </div>

      {/* Alerts List */}
      <div className="space-y-4">
        {alerts.length === 0 ? (
          <Card>
            <div className="text-center py-12">
              <p className="text-gray-400">No alerts found matching the current filters</p>
            </div>
          </Card>
        ) : (
          alerts.map((alert) => (
            <Card key={alert.id} className="p-0 overflow-hidden">
              <div className="p-6">
                <div className="flex items-start justify-between mb-4">
                  <div className="flex items-center gap-3">
                    <div className={`px-3 py-1 rounded-full text-xs font-medium border ${getRiskColor(alert.riskLevel)}`}>
                      {alert.riskLevel}
                    </div>
                    <div className={`px-3 py-1 rounded-full text-xs font-medium ${
                      alert.status === 'active' ? 'bg-cyan-500/10 text-cyan-400 border border-cyan-500/20' :
                      alert.status === 'acknowledged' ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20' :
                      'bg-green-500/10 text-green-400 border border-green-500/20'
                    }`}>
                      {alert.status}
                    </div>
                  </div>
                  <p className="text-sm text-gray-400">
                    {new Date(alert.createdAt).toLocaleString()}
                  </p>
                </div>

                <h3 className="text-lg font-semibold text-white mb-2">
                  {alert.type.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())}
                </h3>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-4">
                  <div>
                    <p className="text-sm text-gray-400">Affected Asset</p>
                    <p className="text-sm text-white">
                      {alert.machineId ? `Machine ${alert.machineId}` : `Production Line ${alert.productionLineId}`}
                    </p>
                  </div>
                  <div>
                    <p className="text-sm text-gray-400">Probability</p>
                    <p className="text-sm text-white font-medium">{formatPercentage(alert.probability)}</p>
                  </div>
                  <div>
                    <p className="text-sm text-gray-400">Predicted Time</p>
                    <p className="text-sm text-white">
                      {new Date(alert.predictedTime).toLocaleString()}
                    </p>
                  </div>
                  {alert.assignedTo && (
                    <div>
                      <p className="text-sm text-gray-400">Assigned To</p>
                      <p className="text-sm text-white">{alert.assignedTo}</p>
                    </div>
                  )}
                </div>

                <div className="mb-4">
                  <p className="text-sm font-medium text-gray-300 mb-2">Contributing Factors</p>
                  <ul className="space-y-1">
                    {alert.contributingFactors.map((factor, idx) => (
                      <li key={idx} className="text-sm text-gray-400 flex items-start gap-2">
                        <span className="text-cyan-400 mt-1">•</span>
                        {factor}
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="p-4 bg-navy-800 rounded-lg">
                  <p className="text-sm font-medium text-gray-300 mb-1">Recommended Action</p>
                  <p className="text-sm text-cyan-400">{alert.recommendedAction}</p>
                </div>
              </div>
            </Card>
          ))
        )}
      </div>
    </div>
  )
}
