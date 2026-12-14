import type {
  DashboardData,
  Machine,
  Alert,
  AlertImpact,
  SimulationRequest,
  SimulationResult,
  AIRecommendationRequest,
  AIRecommendationResponse,
  DependencyNode,
  DependencyEdge,
  TrendDataPoint,
  RiskDistribution,
} from './api.types'

// Mock Dashboard Data
export const getDashboardData = async (): Promise<DashboardData> => ({
  totalProductionLines: 8,
  activeMachines: 42,
  machineHealthPercentage: 87,
  activeDisruptions: 5,
  expectedFinancialLoss: 125000,
  estimatedSavings: 342000,
  productionEfficiency: 92,
  productionLineStatus: [
    { id: 'PL-001', name: 'Assembly Line A', status: 'operational', efficiency: 95, machines: 6 },
    { id: 'PL-002', name: 'Assembly Line B', status: 'operational', efficiency: 91, machines: 5 },
    { id: 'PL-003', name: 'Paint Shop', status: 'degraded', efficiency: 78, machines: 4 },
    { id: 'PL-004', name: 'Welding Station', status: 'operational', efficiency: 88, machines: 6 },
    { id: 'PL-005', name: 'Quality Control', status: 'operational', efficiency: 94, machines: 5 },
    { id: 'PL-006', name: 'Packaging Unit', status: 'operational', efficiency: 89, machines: 4 },
    { id: 'PL-007', name: 'Storage Logistics', status: 'down', efficiency: 0, machines: 6 },
    { id: 'PL-008', name: 'Testing Bay', status: 'operational', efficiency: 96, machines: 6 },
  ],
})

// Mock Machines Data
export const getMachines = async (): Promise<Machine[]> => [
  {
    id: 'M001',
    name: 'CNC Milling Machine',
    productionLineId: 'PL-001',
    status: 'operational',
    health: 92,
    temperature: 65,
    vibration: 2.1,
    lastMaintenance: '2024-12-01',
    predictedFailure: null,
  },
  {
    id: 'M002',
    name: 'Robotic Arm A',
    productionLineId: 'PL-001',
    status: 'warning',
    health: 78,
    temperature: 78,
    vibration: 4.5,
    lastMaintenance: '2024-11-15',
    predictedFailure: '2024-12-20',
  },
  {
    id: 'M003',
    name: 'Conveyor Belt System',
    productionLineId: 'PL-002',
    status: 'operational',
    health: 95,
    temperature: 45,
    vibration: 1.2,
    lastMaintenance: '2024-12-05',
    predictedFailure: null,
  },
  {
    id: 'M004',
    name: 'Hydraulic Press',
    productionLineId: 'PL-003',
    status: 'critical',
    health: 62,
    temperature: 89,
    vibration: 6.8,
    lastMaintenance: '2024-10-20',
    predictedFailure: '2024-12-16',
  },
  {
    id: 'M005',
    name: 'Welding Robot',
    productionLineId: 'PL-004',
    status: 'operational',
    health: 88,
    temperature: 72,
    vibration: 3.2,
    lastMaintenance: '2024-11-28',
    predictedFailure: null,
  },
  {
    id: 'M006',
    name: 'Quality Scanner',
    productionLineId: 'PL-005',
    status: 'operational',
    health: 96,
    temperature: 50,
    vibration: 0.8,
    lastMaintenance: '2024-12-08',
    predictedFailure: null,
  },
]

// Mock Alerts Data
const mockAlerts: Alert[] = [
  {
    id: 'ALT-001',
    type: 'machine_failure',
    machineId: 'M004',
    productionLineId: 'PL-003',
    probability: 87,
    riskLevel: 'Critical',
    predictedTime: '2024-12-16T14:00:00Z',
    contributingFactors: [
      'Elevated temperature (89°C)',
      'High vibration levels (6.8 mm/s)',
      'Overdue maintenance by 56 days',
      'Continuous operation for 48 hours',
    ],
    recommendedAction: 'Schedule immediate maintenance and reduce load by 50%',
    status: 'active',
    createdAt: '2024-12-14T08:00:00Z',
  },
  {
    id: 'ALT-002',
    type: 'machine_failure',
    machineId: 'M002',
    productionLineId: 'PL-001',
    probability: 65,
    riskLevel: 'High',
    predictedTime: '2024-12-20T10:00:00Z',
    contributingFactors: [
      'Increasing vibration trend',
      'Slight temperature elevation',
      'Approaching maintenance window',
    ],
    recommendedAction: 'Schedule preventive maintenance within 72 hours',
    status: 'active',
    createdAt: '2024-12-14T09:30:00Z',
  },
  {
    id: 'ALT-003',
    type: 'material_shortage',
    productionLineId: 'PL-003',
    probability: 72,
    riskLevel: 'High',
    predictedTime: '2024-12-17T08:00:00Z',
    contributingFactors: [
      'Steel coil inventory at 15%',
      'Supplier delivery delayed by 3 days',
      'High consumption rate',
    ],
    recommendedAction: 'Activate alternative supplier or expedite current order',
    status: 'active',
    createdAt: '2024-12-14T10:15:00Z',
  },
  {
    id: 'ALT-004',
    type: 'workforce_issue',
    productionLineId: 'PL-004',
    probability: 45,
    riskLevel: 'Medium',
    predictedTime: '2024-12-18T06:00:00Z',
    contributingFactors: [
      'Scheduled absences on shift B',
      'Insufficient backup personnel',
      'Peak production period',
    ],
    recommendedAction: 'Redistribute workforce or approve overtime shifts',
    status: 'acknowledged',
    acknowledgedBy: 'John Smith',
    assignedTo: 'HR Department',
    createdAt: '2024-12-13T16:00:00Z',
  },
  {
    id: 'ALT-005',
    type: 'quality_deviation',
    productionLineId: 'PL-005',
    probability: 38,
    riskLevel: 'Medium',
    predictedTime: '2024-12-19T12:00:00Z',
    contributingFactors: [
      'Minor calibration drift detected',
      'Environmental temperature variation',
    ],
    recommendedAction: 'Schedule calibration before next production run',
    status: 'active',
    createdAt: '2024-12-14T11:00:00Z',
  },
]

export const getAlerts = async (filters?: {
  type?: string
  riskLevel?: string
  status?: string
}): Promise<Alert[]> => {
  let filtered = [...mockAlerts]
  if (filters?.type) {
    filtered = filtered.filter(a => a.type === filters.type)
  }
  if (filters?.riskLevel) {
    filtered = filtered.filter(a => a.riskLevel === filters.riskLevel)
  }
  if (filters?.status) {
    filtered = filtered.filter(a => a.status === filters.status)
  }
  return filtered
}

export const getAlertImpact = async (alertId: string): Promise<AlertImpact> => ({
  alertId,
  expectedFinancialLoss: 85000,
  potentialDowntime: 12,
  affectedProductionLines: ['PL-003', 'PL-004'],
  affectedCustomerOrders: ['ORD-2024-1256', 'ORD-2024-1259', 'ORD-2024-1262'],
  inventoryImpact: ['Steel coil backlog', 'Finished goods accumulation'],
  riskPriority: 1,
  cascadingEffects: [
    {
      id: 'CE-001',
      description: 'Downstream paint shop will halt due to lack of pre-processed parts',
      severity: 'High',
      estimatedDelay: 8,
    },
    {
      id: 'CE-002',
      description: 'Customer orders ORD-2024-1256 and ORD-2024-1259 at risk of delay',
      severity: 'Critical',
      estimatedDelay: 24,
    },
    {
      id: 'CE-003',
      description: 'Storage unit capacity will be exceeded by halted inventory',
      severity: 'Medium',
      estimatedDelay: 4,
    },
  ],
})

export const approveAlert = async (alertId: string, intervention: string): Promise<void> => {
  const alert = mockAlerts.find(a => a.id === alertId)
  if (alert) {
    alert.status = 'acknowledged'
  }
  console.log(`Alert ${alertId} approved with intervention: ${intervention}`)
}

// Mock Simulation
export const runSimulation = async (request: SimulationRequest): Promise<SimulationResult> => {
  await new Promise(resolve => setTimeout(resolve, 1000)) // Simulate API delay
  
  const baseLoss = request.disruptionScenario.severity === 'Critical' ? 150000 :
                   request.disruptionScenario.severity === 'High' ? 100000 :
                   request.disruptionScenario.severity === 'Medium' ? 50000 : 25000
  
  const interventionEffectiveness = request.intervention.effectiveness / 100
  const savings = baseLoss * interventionEffectiveness - request.interventionCost
  
  return {
    scenario: request.disruptionScenario,
    intervention: request.intervention,
    withoutIntervention: {
      financialLoss: baseLoss,
      downtime: request.disruptionScenario.duration,
      productionLoss: Math.floor(baseLoss / 500),
      affectedOrders: Math.floor(request.disruptionScenario.duration / 4),
    },
    withIntervention: {
      financialLoss: baseLoss * (1 - interventionEffectiveness) + request.interventionCost,
      downtime: request.disruptionScenario.duration * (1 - interventionEffectiveness),
      productionLoss: Math.floor((baseLoss * (1 - interventionEffectiveness)) / 500),
      affectedOrders: Math.floor((request.disruptionScenario.duration * (1 - interventionEffectiveness)) / 4),
    },
    recommendedIntervention: savings > 0,
    estimatedSavings: Math.max(0, savings),
  }
}

export const injectScenario = async (scenario: any): Promise<void> => {
  console.log('Scenario injected:', scenario)
}

// Mock AI Recommendation
export const getAIRecommendation = async (
  request: AIRecommendationRequest
): Promise<AIRecommendationResponse> => {
  await new Promise(resolve => setTimeout(resolve, 1500)) // Simulate API delay
  
  const responses: Record<string, AIRecommendationResponse> = {
    'Why is Machine M004 at risk?': {
      answer: 'Machine M004 (Hydraulic Press) is at critical risk due to multiple sensor anomalies detected over the past 48 hours. The Random Forest model predicts 87% probability of failure within 48 hours.',
      contributingFactors: [
        'Temperature elevated to 89°C (normal: 65-70°C)',
        'Vibration levels at 6.8 mm/s (threshold: 4.0 mm/s)',
        'Maintenance overdue by 56 days',
        'Continuous operation without cooldown periods',
      ],
      recommendations: [
        'Immediate: Reduce machine load by 50%',
        'Within 4 hours: Schedule emergency maintenance',
        'Long-term: Implement predictive maintenance schedule',
      ],
      impactSummary: 'Without intervention, estimated financial loss: $85,000, downtime: 12 hours, 3 customer orders affected.',
      confidence: 0.92,
    },
    'Which production line is most critical?': {
      answer: 'Assembly Line A (PL-001) is currently the most critical production line based on risk assessment. It contributes 35% of total production output and has a high-risk machine (M002) with 65% failure probability.',
      contributingFactors: [
        'Highest production volume (35% of total)',
        'Machine M002 at high risk',
        'Multiple dependent downstream processes',
        '3 high-priority customer orders in queue',
      ],
      recommendations: [
        'Prioritize maintenance for Machine M002',
        'Prepare contingency production capacity',
        'Notify customers of potential delays',
      ],
      impactSummary: 'Disruption would affect 35% of production capacity with estimated $150,000 daily loss.',
      confidence: 0.88,
    },
    'What is the expected financial impact?': {
      answer: 'Based on current active disruptions, the total expected financial impact is $125,000. The most significant contributor is the critical risk at PL-003 (Hydraulic Press) with $85,000 potential loss.',
      contributingFactors: [
        'Critical alert ALT-001: $85,000 potential loss',
        'High alert ALT-002: $25,000 potential loss',
        'High alert ALT-003: $15,000 potential loss',
      ],
      recommendations: [
        'Address critical alert ALT-001 immediately',
        'Activate preventive measures for high-priority alerts',
        'Estimated $342,000 savings possible with interventions',
      ],
      impactSummary: 'Total potential loss: $125,000. Preventable loss with interventions: $342,000.',
      confidence: 0.85,
    },
    'What preventive action should we take?': {
      answer: 'Based on risk-priority analysis, the most impactful preventive action is immediate maintenance on Machine M004 (Hydraulic Press) in the Paint Shop. This intervention has an estimated ROI of 420%.',
      contributingFactors: [
        'Highest probability disruption (87%)',
        'Cascading effects on downstream processes',
        'Preventable loss: $85,000',
        'Intervention cost: $12,000',
      ],
      recommendations: [
        'Schedule emergency maintenance within 4 hours',
        'Reduce load by 50% until maintenance complete',
        'Prepare backup production capacity',
      ],
      impactSummary: 'Action cost: $12,000. Prevented loss: $85,000. Net savings: $73,000.',
      confidence: 0.94,
    },
    'Which customer orders may be delayed?': {
      answer: 'Based on current disruption predictions, 3 customer orders are at risk of delay if preventive actions are not taken.',
      contributingFactors: [
        'ORD-2024-1256: Depends on PL-003 (critical risk)',
        'ORD-2024-1259: Depends on PL-003 (critical risk)',
        'ORD-2024-1262: Downstream dependency on PL-003',
      ],
      recommendations: [
        'Notify customers of potential 24-48 hour delay',
        'Prioritize these orders in production rescheduling',
        'Consider alternative production routes if available',
      ],
      impactSummary: '3 orders at risk, estimated penalty costs: $15,000, customer satisfaction impact: High.',
      confidence: 0.87,
    },
  }
  
  return responses[request.query] || {
    answer: 'Based on the current operational data and AI analysis, I can provide insights into your query. The system has analyzed machine health, production dependencies, and risk factors to generate this response.',
    contributingFactors: [
      'Real-time sensor data analysis',
      'Historical pattern recognition',
      'Dependency graph traversal',
      'Business impact calculation',
    ],
    recommendations: [
      'Review specific alert details for more context',
      'Use the What-If Simulator to explore interventions',
      'Check Business Impact analysis for financial implications',
    ],
    impactSummary: 'For detailed impact analysis, please specify the production line or machine of interest.',
    confidence: 0.75,
  }
}

// Mock Dependency Graph
export const getDependencyGraph = async (): Promise<{
  nodes: DependencyNode[]
  edges: DependencyEdge[]
}> => ({
  nodes: [
    { id: 'S-001', type: 'supplier', name: 'Steel Supplier A', status: 'operational', health: 95 },
    { id: 'S-002', type: 'supplier', name: 'Steel Supplier B', status: 'at_risk', health: 72 },
    { id: 'M-001', type: 'material', name: 'Steel Coils', status: 'at_risk', health: 15 },
    { id: 'M-002', type: 'material', name: 'Paint Supply', status: 'operational', health: 88 },
    { id: 'MC-001', type: 'machine', name: 'CNC Milling', status: 'operational', health: 92 },
    { id: 'MC-002', type: 'machine', name: 'Robotic Arm A', status: 'warning', health: 78 },
    { id: 'MC-003', type: 'machine', name: 'Hydraulic Press', status: 'critical', health: 62 },
    { id: 'MC-004', type: 'machine', name: 'Welding Robot', status: 'operational', health: 88 },
    { id: 'PL-001', type: 'production_line', name: 'Assembly Line A', status: 'operational', health: 91 },
    { id: 'PL-002', type: 'production_line', name: 'Assembly Line B', status: 'operational', health: 88 },
    { id: 'PL-003', type: 'production_line', name: 'Paint Shop', status: 'degraded', health: 78 },
    { id: 'PL-004', type: 'production_line', name: 'Welding Station', status: 'operational', health: 88 },
    { id: 'AS-001', type: 'assembly', name: 'Final Assembly', status: 'operational', health: 94 },
    { id: 'O-001', type: 'order', name: 'ORD-2024-1256', status: 'at_risk', health: 65 },
    { id: 'O-002', type: 'order', name: 'ORD-2024-1259', status: 'at_risk', health: 58 },
    { id: 'O-003', type: 'order', name: 'ORD-2024-1262', status: 'operational', health: 85 },
  ],
  edges: [
    { id: 'E-001', source: 'S-001', target: 'M-001', type: 'supplies', strength: 0.8 },
    { id: 'E-002', source: 'S-002', target: 'M-001', type: 'supplies', strength: 0.5 },
    { id: 'E-003', source: 'M-001', target: 'MC-001', type: 'uses', strength: 0.9 },
    { id: 'E-004', source: 'M-001', target: 'MC-003', type: 'uses', strength: 0.9 },
    { id: 'E-005', source: 'MC-001', target: 'PL-001', type: 'produces', strength: 0.95 },
    { id: 'E-006', source: 'MC-002', target: 'PL-001', type: 'produces', strength: 0.9 },
    { id: 'E-007', source: 'MC-003', target: 'PL-003', type: 'produces', strength: 0.85 },
    { id: 'E-008', source: 'MC-004', target: 'PL-004', type: 'produces', strength: 0.9 },
    { id: 'E-009', source: 'PL-001', target: 'AS-001', type: 'depends_on', strength: 0.95 },
    { id: 'E-010', source: 'PL-003', target: 'AS-001', type: 'depends_on', strength: 0.85 },
    { id: 'E-011', source: 'PL-004', target: 'AS-001', type: 'depends_on', strength: 0.9 },
    { id: 'E-012', source: 'AS-001', target: 'O-001', type: 'depends_on', strength: 0.95 },
    { id: 'E-013', source: 'AS-001', target: 'O-002', type: 'depends_on', strength: 0.9 },
    { id: 'E-014', source: 'AS-001', target: 'O-003', type: 'depends_on', strength: 0.85 },
  ],
})

// Mock Trend Data
export const getProductionEfficiencyTrend = async (): Promise<TrendDataPoint[]> => [
  { timestamp: '2024-12-08', value: 88 },
  { timestamp: '2024-12-09', value: 90 },
  { timestamp: '2024-12-10', value: 87 },
  { timestamp: '2024-12-11', value: 92 },
  { timestamp: '2024-12-12', value: 91 },
  { timestamp: '2024-12-13', value: 94 },
  { timestamp: '2024-12-14', value: 92 },
]

export const getMachineHealthTrend = async (): Promise<TrendDataPoint[]> => [
  { timestamp: '2024-12-08', value: 90 },
  { timestamp: '2024-12-09', value: 89 },
  { timestamp: '2024-12-10', value: 88 },
  { timestamp: '2024-12-11', value: 86 },
  { timestamp: '2024-12-12', value: 85 },
  { timestamp: '2024-12-13', value: 86 },
  { timestamp: '2024-12-14', value: 87 },
]

export const getRiskDistribution = async (): Promise<RiskDistribution[]> => [
  { riskLevel: 'Critical', count: 1, color: '#ef4444' },
  { riskLevel: 'High', count: 2, color: '#f59e0b' },
  { riskLevel: 'Medium', count: 2, color: '#3b82f6' },
  { riskLevel: 'Low', count: 0, color: '#10b981' },
]
