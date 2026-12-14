import { BrowserRouter, Routes, Route } from 'react-router-dom'
import Layout from './components/Layout'
import Overview from './pages/Overview'
import Disruptions from './pages/Disruptions'
import AIInsights from './pages/AIInsights'
import BusinessImpact from './pages/BusinessImpact'
import WhatIfSimulator from './pages/WhatIfSimulator'
import DependencyGraph from './pages/DependencyGraph'
import AlertManagement from './pages/AlertManagement'

function App() {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/disruptions" element={<Disruptions />} />
          <Route path="/ai-insights" element={<AIInsights />} />
          <Route path="/business-impact" element={<BusinessImpact />} />
          <Route path="/what-if" element={<WhatIfSimulator />} />
          <Route path="/dependency-graph" element={<DependencyGraph />} />
          <Route path="/alerts" element={<AlertManagement />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  )
}

export default App
