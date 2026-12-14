import axios from 'axios'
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
} from './api.types'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'true'

const api = axios.create({
  baseURL: API_URL,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Dashboard API
export const getDashboardData = async (): Promise<DashboardData> => {
  if (DEMO_MODE) {
    return await import('./mock-data').then(m => m.getDashboardData())
  }
  const response = await api.get('/api/dashboard')
  return response.data
}

// Machines API
export const getMachines = async (): Promise<Machine[]> => {
  if (DEMO_MODE) {
    return await import('./mock-data').then(m => m.getMachines())
  }
  const response = await api.get('/api/machines')
  return response.data
}

// Alerts API
export const getAlerts = async (filters?: {
  type?: string
  riskLevel?: string
  status?: string
}): Promise<Alert[]> => {
  if (DEMO_MODE) {
    return await import('./mock-data').then(m => m.getAlerts(filters))
  }
  const response = await api.get('/api/alerts', { params: filters })
  return response.data
}

export const getAlertImpact = async (alertId: string): Promise<AlertImpact> => {
  if (DEMO_MODE) {
    return await import('./mock-data').then(m => m.getAlertImpact(alertId))
  }
  const response = await api.get(`/api/alerts/${alertId}/impact`)
  return response.data
}

export const approveAlert = async (alertId: string, intervention: string): Promise<void> => {
  if (DEMO_MODE) {
    return await import('./mock-data').then(m => m.approveAlert(alertId, intervention))
  }
  await api.post(`/api/alerts/${alertId}/approve`, { intervention })
}

// Simulation API
export const runSimulation = async (request: SimulationRequest): Promise<SimulationResult> => {
  if (DEMO_MODE) {
    return await import('./mock-data').then(m => m.runSimulation(request))
  }
  const response = await api.post('/api/simulate', request)
  return response.data
}

// Scenario API
export const injectScenario = async (scenario: any): Promise<void> => {
  if (DEMO_MODE) {
    return await import('./mock-data').then(m => m.injectScenario(scenario))
  }
  await api.post('/api/scenario', scenario)
}

// AI Recommendation API
export const getAIRecommendation = async (
  request: AIRecommendationRequest
): Promise<AIRecommendationResponse> => {
  if (DEMO_MODE) {
    return await import('./mock-data').then(m => m.getAIRecommendation(request))
  }
  const response = await api.post('/api/recommend', request)
  return response.data
}

// Dependency Graph API
export const getDependencyGraph = async (): Promise<{
  nodes: DependencyNode[]
  edges: DependencyEdge[]
}> => {
  if (DEMO_MODE) {
    return await import('./mock-data').then(m => m.getDependencyGraph())
  }
  const response = await api.get('/api/dependency-graph')
  return response.data
}

export { api, DEMO_MODE, API_URL }
