import { useState, useEffect } from 'react'
import { Network, RefreshCw } from 'lucide-react'
import Button from '../components/ui/Button'
import Card from '../components/ui/Card'
import Loading from '../components/ui/Loading'
import { getDependencyGraph } from '../services/api'
import { getStatusColor } from '../lib/utils'
import type { DependencyNode, DependencyEdge } from '../services/api.types'

interface GraphNode extends DependencyNode {
  x: number
  y: number
}

export default function DependencyGraph() {
  const [loading, setLoading] = useState(true)
  const [nodes, setNodes] = useState<GraphNode[]>([])
  const [edges, setEdges] = useState<DependencyEdge[]>([])
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null)
  const [hoveredNode, setHoveredNode] = useState<string | null>(null)

  useEffect(() => {
    loadGraph()
  }, [])

  const loadGraph = async () => {
    try {
      const data = await getDependencyGraph()
      const positionedNodes = layoutNodes(data.nodes)
      setNodes(positionedNodes)
      setEdges(data.edges)
    } catch (error) {
      console.error('Error loading dependency graph:', error)
    } finally {
      setLoading(false)
    }
  }

  // Simple force-directed-like layout
  const layoutNodes = (inputNodes: DependencyNode[]): GraphNode[] => {
    const layers: Record<string, DependencyNode[]> = {
      supplier: [],
      material: [],
      machine: [],
      production_line: [],
      assembly: [],
      order: [],
    }

    inputNodes.forEach(node => {
      if (layers[node.type]) {
        layers[node.type].push(node)
      }
    })

    const positioned: GraphNode[] = []
    const layerOrder = ['supplier', 'material', 'machine', 'production_line', 'assembly', 'order']
    const canvasWidth = 800
    const canvasHeight = 600
    const layerSpacing = canvasWidth / (layerOrder.length + 1)

    layerOrder.forEach((layerType, layerIndex) => {
      const layerNodes = layers[layerType]
      const verticalSpacing = canvasHeight / (layerNodes.length + 1)
      
      layerNodes.forEach((node, nodeIndex) => {
        positioned.push({
          ...node,
          x: layerSpacing * (layerIndex + 1),
          y: verticalSpacing * (nodeIndex + 1),
        })
      })
    })

    return positioned
  }

  const getNodeColor = (status: string) => {
    switch (status) {
      case 'operational': return '#10b981'
      case 'at_risk': return '#f59e0b'
      case 'down': return '#ef4444'
      default: return '#6b7280'
    }
  }

  const getNodeBorderColor = (nodeId: string) => {
    if (hoveredNode && hoveredNode !== nodeId) return '#334155'
    if (selectedNode?.id === nodeId) return '#06b6d4'
    return '#475569'
  }

  const getConnectedEdges = (nodeId: string) => {
    return edges.filter(e => e.source === nodeId || e.target === nodeId)
  }

  const getConnectedNodes = (nodeId: string) => {
    const connectedEdges = getConnectedEdges(nodeId)
    const connectedIds = new Set<string>()
    connectedEdges.forEach(e => {
      connectedIds.add(e.source)
      connectedIds.add(e.target)
    })
    connectedIds.delete(nodeId)
    return Array.from(connectedIds)
  }

  if (loading) return <Loading />

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Production Dependency Graph</h1>
          <p className="text-gray-400 mt-1">Visualize relationships across suppliers, materials, machines, and orders</p>
        </div>
        <Button variant="secondary" onClick={loadGraph}>
          <RefreshCw className="w-4 h-4 mr-2" />
          Refresh
        </Button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Graph Visualization */}
        <div className="lg:col-span-3">
          <Card className="p-0 overflow-hidden">
            <div className="relative bg-navy-800" style={{ height: '600px' }}>
              <svg className="w-full h-full">
                {/* Edges */}
                {edges.map((edge) => {
                  const source = nodes.find(n => n.id === edge.source)
                  const target = nodes.find(n => n.id === edge.target)
                  if (!source || !target) return null
                  
                  const isConnected = hoveredNode && 
                    (hoveredNode === edge.source || hoveredNode === edge.target)
                  
                  return (
                    <g key={edge.id}>
                      <line
                        x1={source.x}
                        y1={source.y}
                        x2={target.x}
                        y2={target.y}
                        stroke={isConnected ? '#06b6d4' : '#334155'}
                        strokeWidth={isConnected ? 2 : 1}
                        opacity={hoveredNode && !isConnected ? 0.2 : 1}
                      />
                      <text
                        x={(source.x + target.x) / 2}
                        y={(source.y + target.y) / 2 - 5}
                        fill="#64748b"
                        fontSize={10}
                        textAnchor="middle"
                        opacity={hoveredNode && !isConnected ? 0.2 : 1}
                      >
                        {edge.type}
                      </text>
                    </g>
                  )
                })}

                {/* Nodes */}
                {nodes.map((node) => {
                  const isConnected = hoveredNode && getConnectedNodes(hoveredNode).includes(node.id)
                  const isDimmed = hoveredNode && hoveredNode !== node.id && !isConnected
                  
                  return (
                    <g key={node.id}>
                      <circle
                        cx={node.x}
                        cy={node.y}
                        r={24}
                        fill={getNodeColor(node.status)}
                        stroke={getNodeBorderColor(node.id)}
                        strokeWidth={selectedNode?.id === node.id ? 3 : 2}
                        opacity={isDimmed ? 0.3 : 1}
                        className="cursor-pointer transition-all"
                        onMouseEnter={() => setHoveredNode(node.id)}
                        onMouseLeave={() => setHoveredNode(null)}
                        onClick={() => setSelectedNode(node)}
                      />
                      <text
                        x={node.x}
                        y={node.y + 4}
                        fill="white"
                        fontSize={10}
                        textAnchor="middle"
                        fontWeight="bold"
                        opacity={isDimmed ? 0.3 : 1}
                        pointerEvents="none"
                      >
                        {node.type.charAt(0).toUpperCase()}
                      </text>
                      <text
                        x={node.x}
                        y={node.y + 40}
                        fill="#e2e8f0"
                        fontSize={11}
                        textAnchor="middle"
                        opacity={isDimmed ? 0.3 : 1}
                        pointerEvents="none"
                      >
                        {node.name.length > 15 ? node.name.substring(0, 15) + '...' : node.name}
                      </text>
                    </g>
                  )
                })}
              </svg>

              {/* Legend */}
              <div className="absolute bottom-4 left-4 bg-navy-900/90 p-3 rounded-lg border border-navy-700">
                <p className="text-xs font-medium text-gray-400 mb-2">Status Legend</p>
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <div className="w-3 h-3 rounded-full bg-green-500" />
                    <span className="text-xs text-gray-300">Operational</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="w-3 h-3 rounded-full bg-amber-500" />
                    <span className="text-xs text-gray-300">At Risk</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="w-3 h-3 rounded-full bg-red-500" />
                    <span className="text-xs text-gray-300">Down</span>
                  </div>
                </div>
              </div>
            </div>
          </Card>
        </div>

        {/* Node Details Panel */}
        <div className="lg:col-span-1">
          {selectedNode ? (
            <Card>
              <h3 className="text-lg font-semibold text-white mb-4">Node Details</h3>
              <div className="space-y-4">
                <div>
                  <p className="text-sm text-gray-400 mb-1">Name</p>
                  <p className="text-base font-medium text-white">{selectedNode.name}</p>
                </div>
                <div>
                  <p className="text-sm text-gray-400 mb-1">Type</p>
                  <p className="text-base text-white capitalize">{selectedNode.type.replace(/_/g, ' ')}</p>
                </div>
                <div>
                  <p className="text-sm text-gray-400 mb-1">Status</p>
                  <div className="flex items-center gap-2">
                    <div className={`w-3 h-3 rounded-full ${getStatusColor(selectedNode.status)}`} />
                    <span className="text-base text-white capitalize">{selectedNode.status.replace(/_/g, ' ')}</span>
                  </div>
                </div>
                <div>
                  <p className="text-sm text-gray-400 mb-1">Health</p>
                  <div className="flex items-center gap-2">
                    <div className="flex-1 h-2 bg-navy-800 rounded-full overflow-hidden">
                      <div 
                        className="h-full bg-cyan-500 rounded-full"
                        style={{ width: `${selectedNode.health}%` }}
                      />
                    </div>
                    <span className="text-sm text-white">{selectedNode.health}%</span>
                  </div>
                </div>

                <div className="pt-4 border-t border-navy-700">
                  <p className="text-sm text-gray-400 mb-2">Connections ({getConnectedEdges(selectedNode.id).length})</p>
                  <div className="space-y-2">
                    {getConnectedEdges(selectedNode.id).map((edge) => {
                      const connectedNodeId = edge.source === selectedNode.id ? edge.target : edge.source
                      const connectedNode = nodes.find(n => n.id === connectedNodeId)
                      if (!connectedNode) return null
                      
                      return (
                        <div key={edge.id} className="p-2 bg-navy-800 rounded-lg">
                          <p className="text-xs text-gray-400 capitalize">{edge.type.replace(/_/g, ' ')}</p>
                          <p className="text-sm text-white">{connectedNode.name}</p>
                        </div>
                      )
                    })}
                  </div>
                </div>

                <Button
                  variant="ghost"
                  onClick={() => setSelectedNode(null)}
                  className="w-full"
                >
                  Clear Selection
                </Button>
              </div>
            </Card>
          ) : (
            <Card>
              <div className="text-center py-8">
                <Network className="w-12 h-12 text-gray-500 mx-auto mb-4" />
                <p className="text-sm text-gray-400">Click on a node to view details</p>
              </div>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
