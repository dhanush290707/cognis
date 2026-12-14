import { useState, useEffect } from 'react'
import { Play, RotateCcw, TrendingUp, TrendingDown, DollarSign, Clock, CheckCircle2 } from 'lucide-react'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts'
import Button from '../components/ui/Button'
import Card from '../components/ui/Card'
import Loading from '../components/ui/Loading'
import { runSimulation } from '../services/api'
import { formatCurrency, formatNumber } from '../lib/utils'
import type { SimulationRequest, SimulationResult, DisruptionScenario, Intervention } from '../services/api.types'

const disruptionScenarios: DisruptionScenario[] = [
  { type: 'Machine Failure', machineId: 'M004', severity: 'Critical', duration: 12 },
  { type: 'Material Shortage', productionLineId: 'PL-003', severity: 'High', duration: 8 },
  { type: 'Workforce Issue', productionLineId: 'PL-004', severity: 'Medium', duration: 6 },
  { type: 'Quality Deviation', productionLineId: 'PL-005', severity: 'Medium', duration: 4 },
]

const interventions: Intervention[] = [
  { id: 'INT-001', name: 'Emergency Maintenance', type: 'preventive_maintenance', cost: 12000, effectiveness: 85 },
  { id: 'INT-002', name: 'Alternative Supplier', type: 'alternative_supplier', cost: 8000, effectiveness: 75 },
  { id: 'INT-003', name: 'Overtime Shift', type: 'overtime_shift', cost: 15000, effectiveness: 70 },
  { id: 'INT-004', name: 'Load Reduction', type: 'preventive_maintenance', cost: 5000, effectiveness: 60 },
  { id: 'INT-005', name: 'Quality Adjustment', type: 'quality_adjustment', cost: 3000, effectiveness: 65 },
]

export default function WhatIfSimulator() {
  const [selectedScenario, setSelectedScenario] = useState<DisruptionScenario>(disruptionScenarios[0])
  const [selectedIntervention, setSelectedIntervention] = useState<Intervention>(interventions[0])
  const [interventionCost, setInterventionCost] = useState(interventions[0].cost)
  const [result, setResult] = useState<SimulationResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [hasSimulated, setHasSimulated] = useState(false)

  useEffect(() => {
    setInterventionCost(selectedIntervention.cost)
  }, [selectedIntervention])

  const handleSimulate = async () => {
    setLoading(true)
    setHasSimulated(false)
    try {
      const request: SimulationRequest = {
        disruptionScenario: selectedScenario,
        intervention: { ...selectedIntervention, cost: interventionCost },
        interventionCost,
      }
      const simulationResult = await runSimulation(request)
      setResult(simulationResult)
      setHasSimulated(true)
    } catch (error) {
      console.error('Error running simulation:', error)
    } finally {
      setLoading(false)
    }
  }

  const handleReset = () => {
    setResult(null)
    setHasSimulated(false)
    setSelectedScenario(disruptionScenarios[0])
    setSelectedIntervention(interventions[0])
    setInterventionCost(interventions[0].cost)
  }

  const chartData = result
    ? [
        {
          name: 'Financial Loss',
          without: result.withoutIntervention.financialLoss,
          with: result.withIntervention.financialLoss,
        },
        {
          name: 'Downtime (hrs)',
          without: result.withoutIntervention.downtime,
          with: result.withIntervention.downtime,
        },
        {
          name: 'Production Loss',
          without: result.withoutIntervention.productionLoss,
          with: result.withIntervention.productionLoss,
        },
        {
          name: 'Affected Orders',
          without: result.withoutIntervention.affectedOrders,
          with: result.withIntervention.affectedOrders,
        },
      ]
    : []

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-white">What-If Simulator</h1>
        <p className="text-gray-400 mt-1">Compare intervention strategies and their projected outcomes</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Configuration Panel */}
        <div className="lg:col-span-1 space-y-4">
          <Card>
            <h3 className="text-lg font-semibold text-white mb-4">Disruption Scenario</h3>
            <div className="space-y-3">
              {disruptionScenarios.map((scenario) => (
                <button
                  key={scenario.type}
                  onClick={() => setSelectedScenario(scenario)}
                  className={`w-full p-4 rounded-lg border text-left transition-all ${
                    selectedScenario.type === scenario.type
                      ? 'bg-red-500/10 border-red-500'
                      : 'bg-navy-800 border-navy-700 hover:border-navy-600'
                  }`}
                >
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-sm font-medium text-white">{scenario.type}</span>
                    <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                      scenario.severity === 'Critical' ? 'bg-red-500/20 text-red-400' :
                      scenario.severity === 'High' ? 'bg-amber-500/20 text-amber-400' :
                      'bg-blue-500/20 text-blue-400'
                    }`}>
                      {scenario.severity}
                    </span>
                  </div>
                  <p className="text-xs text-gray-400">
                    {scenario.machineId ? `Machine ${scenario.machineId}` : `Line ${scenario.productionLineId}`} • {scenario.duration}h duration
                  </p>
                </button>
              ))}
            </div>
          </Card>

          <Card>
            <h3 className="text-lg font-semibold text-white mb-4">Preventive Intervention</h3>
            <div className="space-y-3">
              {interventions.map((intervention) => (
                <button
                  key={intervention.id}
                  onClick={() => setSelectedIntervention(intervention)}
                  className={`w-full p-4 rounded-lg border text-left transition-all ${
                    selectedIntervention.id === intervention.id
                      ? 'bg-cyan-500/10 border-cyan-500'
                      : 'bg-navy-800 border-navy-700 hover:border-navy-600'
                  }`}
                >
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-sm font-medium text-white">{intervention.name}</span>
                    <span className="text-xs text-cyan-400">{intervention.effectiveness}% effective</span>
                  </div>
                  <p className="text-xs text-gray-400">Base cost: {formatCurrency(intervention.cost)}</p>
                </button>
              ))}
            </div>
          </Card>

          <Card>
            <h3 className="text-lg font-semibold text-white mb-4">Intervention Cost</h3>
            <div>
              <label className="block text-sm text-gray-400 mb-2">Adjust Cost</label>
              <input
                type="number"
                value={interventionCost}
                onChange={(e) => setInterventionCost(Number(e.target.value))}
                min={0}
                step={1000}
                className="w-full px-4 py-2 bg-navy-800 border border-navy-700 rounded-lg text-white text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
              />
              <p className="text-xs text-gray-500 mt-2">Enter the actual cost for the intervention</p>
            </div>
          </Card>

          <div className="flex gap-3">
            <Button onClick={handleSimulate} disabled={loading} className="flex-1">
              {loading ? 'Simulating...' : (
                <>
                  <Play className="w-4 h-4 mr-2" />
                  Run Simulation
                </>
              )}
            </Button>
            <Button variant="secondary" onClick={handleReset} disabled={loading}>
              <RotateCcw className="w-4 h-4" />
            </Button>
          </div>
        </div>

        {/* Results Panel */}
        <div className="lg:col-span-2 space-y-4">
          {!hasSimulated ? (
            <Card className="h-full flex items-center justify-center">
              <div className="text-center">
                <div className="w-16 h-16 bg-navy-800 rounded-full flex items-center justify-center mx-auto mb-4">
                  <Play className="w-8 h-8 text-gray-500" />
                </div>
                <h3 className="text-lg font-medium text-white mb-2">Ready to Simulate</h3>
                <p className="text-sm text-gray-400 max-w-sm mx-auto">
                  Select a disruption scenario and intervention, then click "Run Simulation" to compare outcomes.
                </p>
              </div>
            </Card>
          ) : loading ? (
            <Card className="h-full flex items-center justify-center">
              <Loading message="Running simulation..." />
            </Card>
          ) : result ? (
            <>
              {/* Recommendation Banner */}
              <Card className={`p-4 ${result.recommendedIntervention ? 'bg-green-500/10 border-green-500' : 'bg-red-500/10 border-red-500'}`}>
                <div className="flex items-center gap-3">
                  <div className={`p-2 rounded-full ${result.recommendedIntervention ? 'bg-green-500' : 'bg-red-500'}`}>
                    <CheckCircle2 className="w-5 h-5 text-white" />
                  </div>
                  <div className="flex-1">
                    <p className="font-medium text-white">
                      {result.recommendedIntervention ? 'Intervention Recommended' : 'Intervention Not Recommended'}
                    </p>
                    <p className="text-sm text-gray-400">
                      {result.recommendedIntervention
                        ? `Estimated savings: ${formatCurrency(result.estimatedSavings)}`
                        : 'Intervention cost exceeds projected benefits'}
                    </p>
                  </div>
                  {result.recommendedIntervention && (
                    <div className="text-right">
                      <p className="text-2xl font-bold text-green-400">{formatCurrency(result.estimatedSavings)}</p>
                      <p className="text-xs text-gray-400">Net Savings</p>
                    </div>
                  )}
                </div>
              </Card>

              {/* Comparison Chart */}
              <Card>
                <h3 className="text-lg font-semibold text-white mb-4">Outcome Comparison</h3>
                <ResponsiveContainer width="100%" height={300}>
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis 
                      dataKey="name" 
                      stroke="#64748b"
                      fontSize={12}
                    />
                    <YAxis stroke="#64748b" fontSize={12} />
                    <Tooltip 
                      contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: '8px' }}
                      labelStyle={{ color: '#94a3b8' }}
                      itemStyle={{ color: '#e2e8f0' }}
                      formatter={(value: number) => formatNumber(value)}
                    />
                    <Legend 
                      formatter={(value) => <span style={{ color: '#94a3b8' }}>{value}</span>}
                    />
                    <Bar dataKey="without" name="Without Intervention" fill="#ef4444" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="with" name="With Intervention" fill="#10b981" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </Card>

              {/* Detailed Comparison */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Card>
                  <div className="flex items-center gap-2 mb-4">
                    <TrendingDown className="w-5 h-5 text-red-400" />
                    <h3 className="text-lg font-semibold text-white">Without Intervention</h3>
                  </div>
                  <div className="space-y-3">
                    <div className="flex justify-between items-center p-3 bg-navy-800 rounded-lg">
                      <span className="text-sm text-gray-400">Financial Loss</span>
                      <span className="text-lg font-bold text-red-400">{formatCurrency(result.withoutIntervention.financialLoss)}</span>
                    </div>
                    <div className="flex justify-between items-center p-3 bg-navy-800 rounded-lg">
                      <span className="text-sm text-gray-400">Downtime</span>
                      <span className="text-lg font-bold text-white">{result.withoutIntervention.downtime}h</span>
                    </div>
                    <div className="flex justify-between items-center p-3 bg-navy-800 rounded-lg">
                      <span className="text-sm text-gray-400">Production Loss</span>
                      <span className="text-lg font-bold text-white">{formatNumber(result.withoutIntervention.productionLoss)}</span>
                    </div>
                    <div className="flex justify-between items-center p-3 bg-navy-800 rounded-lg">
                      <span className="text-sm text-gray-400">Affected Orders</span>
                      <span className="text-lg font-bold text-white">{result.withoutIntervention.affectedOrders}</span>
                    </div>
                  </div>
                </Card>

                <Card>
                  <div className="flex items-center gap-2 mb-4">
                    <TrendingUp className="w-5 h-5 text-green-400" />
                    <h3 className="text-lg font-semibold text-white">With Intervention</h3>
                  </div>
                  <div className="space-y-3">
                    <div className="flex justify-between items-center p-3 bg-navy-800 rounded-lg">
                      <span className="text-sm text-gray-400">Financial Loss</span>
                      <span className="text-lg font-bold text-green-400">{formatCurrency(result.withIntervention.financialLoss)}</span>
                    </div>
                    <div className="flex justify-between items-center p-3 bg-navy-800 rounded-lg">
                      <span className="text-sm text-gray-400">Downtime</span>
                      <span className="text-lg font-bold text-white">{result.withIntervention.downtime.toFixed(1)}h</span>
                    </div>
                    <div className="flex justify-between items-center p-3 bg-navy-800 rounded-lg">
                      <span className="text-sm text-gray-400">Production Loss</span>
                      <span className="text-lg font-bold text-white">{formatNumber(result.withIntervention.productionLoss)}</span>
                    </div>
                    <div className="flex justify-between items-center p-3 bg-navy-800 rounded-lg">
                      <span className="text-sm text-gray-400">Affected Orders</span>
                      <span className="text-lg font-bold text-white">{result.withIntervention.affectedOrders}</span>
                    </div>
                  </div>
                </Card>
              </div>

              {/* Intervention Summary */}
              <Card>
                <h3 className="text-lg font-semibold text-white mb-4">Intervention Summary</h3>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  <div className="p-4 bg-navy-800 rounded-lg">
                    <p className="text-sm text-gray-400 mb-1">Intervention</p>
                    <p className="text-lg font-bold text-white">{result.intervention.name}</p>
                  </div>
                  <div className="p-4 bg-navy-800 rounded-lg">
                    <p className="text-sm text-gray-400 mb-1">Cost</p>
                    <p className="text-lg font-bold text-white">{formatCurrency(result.intervention.cost)}</p>
                  </div>
                  <div className="p-4 bg-navy-800 rounded-lg">
                    <p className="text-sm text-gray-400 mb-1">Effectiveness</p>
                    <p className="text-lg font-bold text-cyan-400">{result.intervention.effectiveness}%</p>
                  </div>
                </div>
              </Card>
            </>
          ) : null}
        </div>
      </div>
    </div>
  )
}
