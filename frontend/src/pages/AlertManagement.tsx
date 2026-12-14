import { useState, useEffect } from 'react'
import { Check, X, User, Clock, ArrowRight } from 'lucide-react'
import Button from '../components/ui/Button'
import Card from '../components/ui/Card'
import Loading from '../components/ui/Loading'
import { getAlerts, approveAlert } from '../services/api'
import { getRiskColor, formatPercentage } from '../lib/utils'
import type { Alert } from '../services/api.types'

export default function AlertManagement() {
  const [loading, setLoading] = useState(true)
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [filter, setFilter] = useState<'all' | 'active' | 'acknowledged' | 'resolved'>('all')
  const [processing, setProcessing] = useState<string | null>(null)

  useEffect(() => {
    loadAlerts()
  }, [filter])

  const loadAlerts = async () => {
    try {
      const data = await getAlerts(
        filter === 'all' ? undefined : { status: filter }
      )
      setAlerts(data)
    } catch (error) {
      console.error('Error loading alerts:', error)
    } finally {
      setLoading(false)
    }
  }

  const handleAcknowledge = async (alert: Alert) => {
    setProcessing(alert.id)
    try {
      await approveAlert(alert.id, 'Acknowledged via dashboard')
      setAlerts(prev => prev.map(a => 
        a.id === alert.id 
          ? { ...a, status: 'acknowledged' as const, acknowledgedBy: 'Current User' }
          : a
      ))
    } catch (error) {
      console.error('Error acknowledging alert:', error)
    } finally {
      setProcessing(null)
    }
  }

  const handleResolve = async (alert: Alert) => {
    setProcessing(alert.id)
    try {
      await approveAlert(alert.id, 'Resolved via dashboard')
      setAlerts(prev => prev.map(a => 
        a.id === alert.id 
          ? { ...a, status: 'resolved' as const }
          : a
      ))
    } catch (error) {
      console.error('Error resolving alert:', error)
    } finally {
      setProcessing(null)
    }
  }

  const filteredAlerts = alerts

  if (loading) return <Loading />

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Alert Management</h1>
          <p className="text-gray-400 mt-1">Monitor, acknowledge, and resolve disruption alerts</p>
        </div>
      </div>

      {/* Filter Tabs */}
      <div className="flex gap-2">
        {(['all', 'active', 'acknowledged', 'resolved'] as const).map((status) => (
          <button
            key={status}
            onClick={() => setFilter(status)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
              filter === status
                ? 'bg-cyan-500 text-white'
                : 'bg-navy-800 text-gray-300 hover:bg-navy-700'
            }`}
          >
            {status.charAt(0).toUpperCase() + status.slice(1)}
            {status !== 'all' && (
              <span className="ml-2 px-2 py-0.5 bg-navy-900 rounded-full text-xs">
                {alerts.filter(a => a.status === status).length}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <Card className="p-4">
          <p className="text-sm text-gray-400">Total</p>
          <p className="text-2xl font-bold text-white mt-1">{alerts.length}</p>
        </Card>
        <Card className="p-4">
          <p className="text-sm text-gray-400">Active</p>
          <p className="text-2xl font-bold text-cyan-400 mt-1">
            {alerts.filter(a => a.status === 'active').length}
          </p>
        </Card>
        <Card className="p-4">
          <p className="text-sm text-gray-400">Acknowledged</p>
          <p className="text-2xl font-bold text-amber-400 mt-1">
            {alerts.filter(a => a.status === 'acknowledged').length}
          </p>
        </Card>
        <Card className="p-4">
          <p className="text-sm text-gray-400">Resolved</p>
          <p className="text-2xl font-bold text-green-400 mt-1">
            {alerts.filter(a => a.status === 'resolved').length}
          </p>
        </Card>
      </div>

      {/* Alerts List */}
      <div className="space-y-4">
        {filteredAlerts.length === 0 ? (
          <Card>
            <div className="text-center py-12">
              <p className="text-gray-400">No alerts found</p>
            </div>
          </Card>
        ) : (
          filteredAlerts.map((alert) => (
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
                  <div className="flex items-center gap-2 text-sm text-gray-400">
                    <Clock className="w-4 h-4" />
                    {new Date(alert.createdAt).toLocaleString()}
                  </div>
                </div>

                <h3 className="text-lg font-semibold text-white mb-3">
                  {alert.type.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())}
                </h3>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-4">
                  <div>
                    <p className="text-sm text-gray-400">Affected Asset</p>
                    <p className="text-sm text-white font-medium">
                      {alert.machineId ? `Machine ${alert.machineId}` : `Line ${alert.productionLineId}`}
                    </p>
                  </div>
                  <div>
                    <p className="text-sm text-gray-400">Probability</p>
                    <p className="text-sm text-white font-medium">{formatPercentage(alert.probability)}</p>
                  </div>
                  <div>
                    <p className="text-sm text-gray-400">Predicted Time</p>
                    <p className="text-sm text-white font-medium">
                      {new Date(alert.predictedTime).toLocaleString()}
                    </p>
                  </div>
                </div>

                {alert.acknowledgedBy && (
                  <div className="flex items-center gap-2 p-3 bg-navy-800 rounded-lg mb-4">
                    <User className="w-4 h-4 text-gray-400" />
                    <span className="text-sm text-gray-300">
                      Acknowledged by <span className="text-white font-medium">{alert.acknowledgedBy}</span>
                    </span>
                  </div>
                )}

                {alert.assignedTo && (
                  <div className="mb-4">
                    <p className="text-sm text-gray-400 mb-1">Assigned To</p>
                    <p className="text-sm text-white">{alert.assignedTo}</p>
                  </div>
                )}

                <div className="p-4 bg-navy-800 rounded-lg mb-4">
                  <p className="text-sm font-medium text-gray-300 mb-1">Recommended Action</p>
                  <p className="text-sm text-cyan-400">{alert.recommendedAction}</p>
                </div>

                {alert.status === 'active' && (
                  <div className="flex gap-3">
                    <Button
                      onClick={() => handleAcknowledge(alert)}
                      disabled={processing === alert.id}
                      variant="secondary"
                      className="flex-1"
                    >
                      {processing === alert.id ? (
                        'Processing...'
                      ) : (
                        <>
                          <Check className="w-4 h-4 mr-2" />
                          Acknowledge
                        </>
                      )}
                    </Button>
                    <Button
                      onClick={() => handleResolve(alert)}
                      disabled={processing === alert.id}
                      className="flex-1"
                    >
                      {processing === alert.id ? (
                        'Processing...'
                      ) : (
                        <>
                          <X className="w-4 h-4 mr-2" />
                          Mark Resolved
                        </>
                      )}
                    </Button>
                  </div>
                )}

                {alert.status === 'acknowledged' && (
                  <Button
                    onClick={() => handleResolve(alert)}
                    disabled={processing === alert.id}
                    className="w-full"
                  >
                    {processing === alert.id ? (
                      'Processing...'
                    ) : (
                      <>
                        <Check className="w-4 h-4 mr-2" />
                        Mark as Resolved
                      </>
                    )}
                  </Button>
                )}
              </div>
            </Card>
          ))
        )}
      </div>
    </div>
  )
}
