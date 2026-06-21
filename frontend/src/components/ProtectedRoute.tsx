import React from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { RefreshCw } from 'lucide-react'

interface ProtectedRouteProps {
  children: React.ReactNode
}

export default function ProtectedRoute({ children }: ProtectedRouteProps) {
  const { isAuthenticated, loading } = useAuth()

  if (loading) {
    return (
      <div className="min-h-screen bg-[#0b0d19] flex flex-col items-center justify-center gap-4 text-slate-400">
        <div className="relative">
          <div className="w-12 h-12 rounded-full border-2 border-brand-500/20 border-t-brand-500 animate-spin" />
          <RefreshCw size={16} className="absolute inset-0 m-auto text-brand-400 animate-pulse" />
        </div>
        <p className="text-sm font-medium animate-pulse tracking-wide">Securing session...</p>
      </div>
    )
  }

  if (!isAuthenticated) {
    // Redirect to home page if not authenticated
    return <Navigate to="/" replace />
  }

  return <>{children}</>
}
