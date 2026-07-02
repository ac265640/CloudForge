import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { Toaster } from 'react-hot-toast'
import Home from './pages/Home'
import Dashboard from './pages/Dashboard'
import NewRequest from './pages/NewRequest'
import DeploymentDetail from './pages/DeploymentDetail'
import ResourceGroupAnalyzer from './pages/ResourceGroupAnalyzer'
import ProtectedRoute from './components/ProtectedRoute'

export default function App() {
  return (
    <BrowserRouter>
      {/* Toast notifications */}
      <Toaster
        position="top-right"
        toastOptions={{
          style: {
            background: '#1a1d27',
            color: '#f1f5f9',
            border: '1px solid #2a2d3e',
            borderRadius: '12px',
            fontSize: '14px',
          },
          success: { iconTheme: { primary: '#4ade80', secondary: '#1a1d27' } },
          error:   { iconTheme: { primary: '#f87171', secondary: '#1a1d27' } },
        }}
      />

      <Routes>
        <Route path="/"                         element={<Home />} />
        <Route path="/dashboard"                element={
          <ProtectedRoute>
            <Dashboard />
          </ProtectedRoute>
        } />
        <Route path="/new-request"              element={
          <ProtectedRoute>
            <NewRequest />
          </ProtectedRoute>
        } />
        <Route path="/deployments/:id"          element={
          <ProtectedRoute>
            <DeploymentDetail />
          </ProtectedRoute>
        } />
        <Route path="/resource-group-analyzer"  element={
          <ProtectedRoute>
            <ResourceGroupAnalyzer />
          </ProtectedRoute>
        } />
        {/* Catch-all → Home */}
        <Route path="*"                         element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}

