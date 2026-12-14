// Dashboard Types
export interface DashboardData {
  totalProductionLines: number
  activeMachines: number
  machineHealthPercentage: number
  activeDisruptions: number
  expectedFinancialLoss: number
  estimatedSavings: number
  productionEfficiency: number
  productionLineStatus: ProductionLineStatus[]
}

export interface ProductionLineStatus {
  id: string
  name: string
  status: 'operational' | 'degraded' | 'down'
  efficiency: number
  machines: number
}

// Machine Types
export interface Machine {
  id: string
  name: string
  productionLineId: string
  status: 'operational' | 'warning' | 'critical' | 'down'
  health: number
  temperature: number
  vibration: number
  lastMaintenance: string
  predictedFailure: string | null
}

// Alert Types
export interface Alert {
  id: string
  type: 'machine_failure' | 'material_shortage' | 'workforce_issue' | 'quality_deviation' | 'demand_fluctuation'
  machineId?: string
  productionLineId?: string
  probability: number
  riskLevel: 'Low' | 'Medium' | 'High' | 'Critical'
  predictedTime: string
  contributingFactors: string[]
  recommendedAction: string
  status: 'active' | 'acknowledged' | 'resolved'
  acknowledgedBy?: string
  assignedTo?: string
  createdAt: string
}

export interface AlertImpact {
  alertId: string
  expectedFinancialLoss: number
  potentialDowntime: number
  affectedProductionLines: string[]
  affectedCustomerOrders: string[]
  inventoryImpact: string[]
  riskPriority: number
  cascadingEffects: CascadingEffect[]
}

export interface CascadingEffect {
  id: string
  description: string
  severity: 'Low' | 'Medium' | 'High' | 'Critical'
  estimatedDelay: number
}

// Simulation Types
export interface SimulationRequest {
  disruptionScenario: DisruptionScenario
  intervention: Intervention
  interventionCost: number
}

export interface DisruptionScenario {
  type: string
  machineId?: string
  productionLineId?: string
  severity: 'Low' | 'Medium' | 'High' | 'Critical'
  duration: number
}

export interface Intervention {
  id: string
  name: string
  type: 'preventive_maintenance' | 'alternative_supplier' | 'overtime_shift' | 'quality_adjustment' | 'demand_scaling'
  cost: number
  effectiveness: number
}

export interface SimulationResult {
  scenario: DisruptionScenario
  intervention: Intervention
  withoutIntervention: SimulationOutcome
  withIntervention: SimulationOutcome
  recommendedIntervention: boolean
  estimatedSavings: number
}

export interface SimulationOutcome {
  financialLoss: number
  downtime: number
  productionLoss: number
  affectedOrders: number
}

// AI Recommendation Types
export interface AIRecommendationRequest {
  query: string
  context?: {
    alertId?: string
    machineId?: string
    productionLineId?: string
  }
}

export interface AIRecommendationResponse {
  answer: string
  contributingFactors: string[]
  recommendations: string[]
  impactSummary: string
  confidence: number
}

// Dependency Graph Types
export interface DependencyNode {
  id: string
  type: 'supplier' | 'material' | 'machine' | 'production_line' | 'assembly' | 'order'
  name: string
  status: 'operational' | 'at_risk' | 'down'
  health: number
}

export interface DependencyEdge {
  id: string
  source: string
  target: string
  type: 'supplies' | 'uses' | 'produces' | 'depends_on'
  strength: number
}

// Production Trend Data
export interface TrendDataPoint {
  timestamp: string
  value: number
  label?: string
}

export interface RiskDistribution {
  riskLevel: string
  count: number
  color: string
}
