import { useState, useEffect } from 'react'
import Layout from '../components/Layout/Layout'
import {
  PlusCircle, Search, Server, Calendar,
  DollarSign, ArrowRight, ShieldAlert, Activity, RefreshCw,
  CheckCircle, AlertTriangle
} from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import {
  listDeployments, nukeDeployments,
  getCleanupRecommendations, updateCleanupStatus,
  getMigrationSuggestions, updateMigrationStatus
} from '../services/api'
import toast from 'react-hot-toast'

interface Deployment {
  id: string
  project_name: string
  environment: string
  region: string
  resource_group_name: string
  status: string
  created_at: string
  deployed_at: string | null
  estimated_daily_cost_usd: number
  expiry_date: string | null
  github_pr_url: string | null
  drift_detected: boolean
}

interface CleanupItem {
  id: string
  resource_name: string
  resource_type: string
  reason: string
  idle_days: number | null
  cpu_avg_percent: number | null
  estimated_monthly_waste: number
  resource_group: string
  status: string
  created_at: string | null
}

interface MigrationItem {
  id: string
  deployment_id: string | null
  current_resource: string
  current_cost_monthly: number | null
  suggested_resource: string
  suggested_cost_monthly: number | null
  reason: string | null
  effort_level: string
  estimated_monthly_saving: number | null
  migration_steps: string[] | null
  status: string
  created_at: string | null
}

type DashTab = 'deployments' | 'cleanup' | 'migration'

export default function Dashboard() {
  const navigate = useNavigate()
  const [activeTab, setActiveTab] = useState<DashTab>('deployments')
  const [deployments, setDeployments] = useState<Deployment[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [envFilter, setEnvFilter] = useState('all')
  const [statusFilter, setStatusFilter] = useState('all')
  // Cleanup tab
  const [cleanupItems, setCleanupItems] = useState<CleanupItem[]>([])
  const [cleanupLoading, setCleanupLoading] = useState(false)
  const [cleanupTotal, setCleanupTotal] = useState(0)
  // Migration tab
  const [migrationItems, setMigrationItems] = useState<MigrationItem[]>([])
  const [migrationLoading, setMigrationLoading] = useState(false)
  const [migrationTotal, setMigrationTotal] = useState(0)
  const [expandedMigration, setExpandedMigration] = useState<string | null>(null)

  const fetchDeployments = async () => {
    try {
      const res = await listDeployments()
      setDeployments(res.data)
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to fetch deployments'
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }

  const handleNuke = async (e: React.MouseEvent) => {
    e.stopPropagation()
    if (!window.confirm('Are you absolutely sure you want to NUKE (destroy) all non-production resources? This will immediately tear down all active development and staging environments.')) {
      return
    }

    try {
      toast.loading('Initiating emergency nuke sequence...', { id: 'nuke-toast' })
      const res = await nukeDeployments()
      toast.success(res.data.message || 'Emergency nuke sequence completed!', { id: 'nuke-toast' })
      fetchDeployments()
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Nuke sequence failed'
      toast.error(message, { id: 'nuke-toast' })
    }
  }

  const fetchCleanup = async () => {
    setCleanupLoading(true)
    try {
      const res = await getCleanupRecommendations()
      setCleanupItems(res.data.recommendations || [])
      setCleanupTotal(res.data.total_estimated_monthly_waste || 0)
    } catch (err) {
      console.error('Cleanup fetch failed', err)
    } finally {
      setCleanupLoading(false)
    }
  }

  const fetchMigration = async () => {
    setMigrationLoading(true)
    try {
      const res = await getMigrationSuggestions()
      setMigrationItems(res.data.suggestions || [])
      setMigrationTotal(res.data.total_estimated_monthly_saving || 0)
    } catch (err) {
      console.error('Migration fetch failed', err)
    } finally {
      setMigrationLoading(false)
    }
  }

  const handleCleanupAction = async (id: string, status: 'actioned' | 'dismissed') => {
    try {
      await updateCleanupStatus(id, status)
      toast.success(status === 'actioned' ? 'Marked as actioned!' : 'Dismissed')
      fetchCleanup()
    } catch {
      toast.error('Update failed')
    }
  }

  const handleMigrationAction = async (id: string, status: 'actioned' | 'dismissed') => {
    try {
      await updateMigrationStatus(id, status)
      toast.success(status === 'actioned' ? 'Marked as actioned!' : 'Dismissed')
      fetchMigration()
    } catch {
      toast.error('Update failed')
    }
  }

  useEffect(() => {
    fetchDeployments()
    // Poll status every 5 seconds for running/queued tasks
    const interval = setInterval(fetchDeployments, 5000)
    return () => clearInterval(interval)
  }, [])

  useEffect(() => {
    if (activeTab === 'cleanup') fetchCleanup()
    if (activeTab === 'migration') fetchMigration()
  }, [activeTab])

  // ── Budget Metrics ────────────────────────────────────────────────────────
  const activeDeployments = deployments.filter((d) => d.status !== 'destroyed' && d.status !== 'rejected')
  const totalDailyCost = activeDeployments.reduce((sum, d) => sum + d.estimated_daily_cost_usd, 0)
  const monthlyProjectedCost = totalDailyCost * 30
  const totalBudget = 200
  const isBudgetWarning = monthlyProjectedCost > 150
  const isBudgetCritical = monthlyProjectedCost > 180

  // ── Filters ───────────────────────────────────────────────────────────────
  const filtered = deployments.filter((d) => {
    const matchesSearch = d.project_name.toLowerCase().includes(search.toLowerCase()) ||
                          d.resource_group_name.toLowerCase().includes(search.toLowerCase())
    const matchesEnv = envFilter === 'all' || d.environment === envFilter
    const matchesStatus = statusFilter === 'all' || d.status === statusFilter
    return matchesSearch && matchesEnv && matchesStatus
  })

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'success':
        return <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">Success</span>
      case 'failed':
        return <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-500/10 text-rose-400 border border-rose-500/20">Failed</span>
      case 'running':
        return (
          <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-sky-500/10 text-sky-400 border border-sky-500/20 flex items-center gap-1.5 animate-pulse">
            <span className="w-1.5 h-1.5 rounded-full bg-sky-400 animate-ping" />
            Running
          </span>
        )
      case 'queued':
        return <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-500/10 text-amber-400 border border-amber-500/20">Queued</span>
      case 'pending_approval':
        return <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-purple-500/10 text-purple-400 border border-purple-500/20">Pending Approval</span>
      case 'pending_decommission_approval':
        return <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-purple-950 text-purple-300 border border-purple-800/40">Pending Destroy Approval</span>
      case 'decommissioning':
        return (
          <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-500/10 text-amber-400 border border-amber-500/20 flex items-center gap-1.5 animate-pulse">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-ping" />
            Decommissioning
          </span>
        )
      case 'destroy_failed':
        return <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-950 text-rose-400 border border-rose-800/40">Destroy Failed</span>
      case 'rejected':
        return <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-500/10 text-slate-400 border border-slate-500/20">Rejected</span>
      case 'destroyed':
        return <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-800 text-slate-400">Destroyed</span>
      default:
        return <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-700 text-slate-300">{status}</span>
    }
  }

  const getEnvBadge = (env: string) => {
    switch (env) {
      case 'prod':
        return <span className="text-xs px-2 py-0.5 rounded bg-rose-950/40 text-rose-400 border border-rose-800/30 uppercase font-mono">prod</span>
      case 'staging':
        return <span className="text-xs px-2 py-0.5 rounded bg-indigo-950/40 text-indigo-400 border border-indigo-800/30 uppercase font-mono">staging</span>
      default:
        return <span className="text-xs px-2 py-0.5 rounded bg-sky-950/40 text-sky-400 border border-sky-800/30 uppercase font-mono">dev</span>
    }
  }

  return (
    <Layout title="Dashboard" subtitle="Track and manage your self-service cloud deployments">
      {/* ── Budget Tracker Banner ────────────────────────────────────────────── */}
      <div className={`mb-6 rounded-2xl border p-5 bg-surface-card border-surface-border transition-all duration-300 ${
        isBudgetCritical ? 'border-rose-500/30 bg-rose-950/5' : isBudgetWarning ? 'border-amber-500/30 bg-amber-950/5' : ''
      }`}>
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <DollarSign size={18} className={isBudgetCritical ? 'text-rose-400' : isBudgetWarning ? 'text-amber-400' : 'text-brand-400'} />
              <h3 className="font-semibold text-white">Azure Platform Budget</h3>
            </div>
            <p className="text-xs text-slate-400 max-w-xl">
              Calculated from active provisioned services ($200.00 credits limit).
            </p>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-3 gap-6 text-left shrink-0">
            <div>
              <p className="text-slate-500 text-[10px] uppercase font-semibold tracking-wider">Active Cost/Day</p>
              <p className="text-lg font-bold text-white">${totalDailyCost.toFixed(2)}</p>
            </div>
            <div>
              <p className="text-slate-500 text-[10px] uppercase font-semibold tracking-wider">Projected/Month</p>
              <p className={`text-lg font-bold ${isBudgetCritical ? 'text-rose-400' : isBudgetWarning ? 'text-amber-400' : 'text-white'}`}>
                ${monthlyProjectedCost.toFixed(2)}
              </p>
            </div>
            <div className="col-span-2 md:col-span-1">
              <p className="text-slate-500 text-[10px] uppercase font-semibold tracking-wider">Credits Left</p>
              <p className="text-lg font-bold text-brand-400">${Math.max(totalBudget - monthlyProjectedCost, 0).toFixed(2)}</p>
            </div>
          </div>
        </div>

        {/* Budget Alert messages */}
        {isBudgetCritical ? (
          <div className="mt-4 flex items-center gap-2 text-xs text-rose-400 bg-rose-950/30 px-3 py-2 rounded-lg border border-rose-800/20">
            <ShieldAlert size={14} />
            <span>CRITICAL BUDGET ALERT: Monthly projected spend is exceeding $180. Please destroy unused test environments immediately.</span>
          </div>
        ) : isBudgetWarning ? (
          <div className="mt-4 flex items-center gap-2 text-xs text-amber-400 bg-amber-950/30 px-3 py-2 rounded-lg border border-amber-800/20">
            <ShieldAlert size={14} />
            <span>WARNING: Monthly projected spend is exceeding $150 threshold limit.</span>
          </div>
        ) : null}

        {/* Active Spend Breakdown Table and Emergency Nuke Button */}
        {activeDeployments.length > 0 && (
          <div className="mt-5 pt-4 border-t border-surface-border/50">
            <div className="flex items-center justify-between mb-3">
              <span className="text-xs font-semibold text-slate-300">Active Resources Cost Breakdown</span>
              {activeDeployments.some((d) => d.environment !== 'prod') && (
                <button
                  onClick={handleNuke}
                  className="px-3 py-1.5 rounded-lg text-xs font-bold bg-rose-500 hover:bg-rose-600 active:bg-rose-700 text-white flex items-center gap-1.5 transition-all shadow-md shadow-rose-950/20 animate-pulse hover:animate-none"
                >
                  <ShieldAlert size={12} />
                  Nuke All Dev/Staging
                </button>
              )}
            </div>
            
            <div className="overflow-x-auto rounded-xl border border-surface-border bg-surface-card/40">
              <table className="min-w-full divide-y divide-surface-border/40 text-xs">
                <thead>
                  <tr className="bg-surface/50 text-slate-400 font-semibold">
                    <th className="px-4 py-2 text-left">Project</th>
                    <th className="px-4 py-2 text-left">Environment</th>
                    <th className="px-4 py-2 text-left">Resource Group</th>
                    <th className="px-4 py-2 text-right">Daily Cost</th>
                    <th className="px-4 py-2 text-right">Monthly Cost</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-surface-border/20 text-slate-300">
                  {activeDeployments.map((dep) => (
                    <tr key={dep.id} className="hover:bg-surface-border/10 transition-colors">
                      <td className="px-4 py-2 font-medium text-white">
                        <Link to={`/deployments/${dep.id}`} className="hover:text-brand-400 hover:underline">
                          {dep.project_name}
                        </Link>
                      </td>
                      <td className="px-4 py-2">{getEnvBadge(dep.environment)}</td>
                      <td className="px-4 py-2 font-mono text-[11px] text-slate-400">{dep.resource_group_name}</td>
                      <td className="px-4 py-2 text-right text-brand-400 font-mono">${(dep.estimated_daily_cost_usd * 30).toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* ── Tab Bar ──────────────────────────────────────────────────────────── */}
      <div className="flex border-b border-surface-border mb-6">
        <button
          onClick={() => setActiveTab('deployments')}
          className={`px-5 py-2.5 text-sm font-semibold border-b-2 transition-all ${
            activeTab === 'deployments'
              ? 'border-brand-500 text-white font-bold'
              : 'border-transparent text-slate-400 hover:text-white'
          }`}
        >
          🗂️ Deployments ({deployments.length})
        </button>
        <button
          onClick={() => setActiveTab('cleanup')}
          className={`px-5 py-2.5 text-sm font-semibold border-b-2 transition-all ${
            activeTab === 'cleanup'
              ? 'border-brand-500 text-white font-bold'
              : 'border-transparent text-slate-400 hover:text-white'
          }`}
        >
          🗑️ Cleanup ({cleanupItems.length})
        </button>
        <button
          onClick={() => setActiveTab('migration')}
          className={`px-5 py-2.5 text-sm font-semibold border-b-2 transition-all ${
            activeTab === 'migration'
              ? 'border-brand-500 text-white font-bold'
              : 'border-transparent text-slate-400 hover:text-white'
          }`}
        >
          💡 Migrations ({migrationItems.length})
        </button>
      </div>

      {activeTab === 'deployments' && (
        <>
          {/* ── Filters and Actions Header ───────────────────────────────────────── */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
            <div className="flex flex-1 items-center gap-3 max-w-md">
              <div className="relative flex-1">
                <Search size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500" />
                <input
                  className="input pl-10"
                  placeholder="Search by project name..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>

              <div className="relative shrink-0">
                <select
                  className="input pr-8 py-2 bg-surface border border-surface-border text-xs text-slate-300"
                  value={envFilter}
                  onChange={(e) => setEnvFilter(e.target.value)}
                >
                  <option value="all">All Envs</option>
                  <option value="dev">Dev</option>
                  <option value="staging">Staging</option>
                  <option value="prod">Prod</option>
                </select>
              </div>

              <div className="relative shrink-0">
                <select
                  className="input pr-8 py-2 bg-surface border border-surface-border text-xs text-slate-300"
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                >
                  <option value="all">All Status</option>
                  <option value="success">Success</option>
                  <option value="running">Running</option>
                  <option value="queued">Queued</option>
                  <option value="pending_approval">Pending Approval</option>
                  <option value="failed">Failed</option>
                  <option value="destroyed">Destroyed</option>
                </select>
              </div>
            </div>

            <Link to="/new-request" className="btn-primary shrink-0">
              <PlusCircle size={16} />
              New Deployment
            </Link>
          </div>

          {/* ── Deployments Grid ─────────────────────────────────────────────────── */}
          {loading ? (
            <div className="flex flex-col items-center justify-center py-24 gap-3 text-slate-400">
              <RefreshCw size={24} className="animate-spin text-brand-400" />
              <p className="text-sm">Fetching deployments list...</p>
            </div>
          ) : filtered.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-20 bg-surface-card/30 rounded-2xl border border-surface-border border-dashed text-center">
              <Server size={32} className="text-slate-600 mb-3" />
              <h4 className="text-sm font-semibold text-white mb-1">No matching deployments</h4>
              <p className="text-xs text-slate-500 max-w-xs mb-4">
                Try adjusting your search query or filters, or launch a new request to spin up Azure resources.
              </p>
              <Link to="/new-request" className="btn-secondary py-2 px-4 text-xs font-semibold">
                Create Request
              </Link>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {filtered.map((deployment) => (
                <div
                  key={deployment.id}
                  onClick={() => navigate(`/deployments/${deployment.id}`)}
                  className="group rounded-2xl border border-surface-border bg-surface-card p-5 hover:border-brand-500/30 hover:bg-brand-950/5 transition-all duration-300 cursor-pointer flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-center justify-between gap-3 mb-3">
                      <div className="flex items-center gap-1.5">
                        {getEnvBadge(deployment.environment)}
                        {migrationItems.some(m => m.deployment_id === deployment.id && m.status === 'pending') && (
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-brand-500/20 text-brand-400 border border-brand-500/30 animate-pulse">
                            💡 Migration Available
                          </span>
                        )}
                      </div>
                      {getStatusBadge(deployment.status)}
                    </div>

                    <h3 className="text-base font-semibold text-white group-hover:text-brand-400 transition-colors">
                      {deployment.project_name}
                    </h3>
                    
                    <p className="text-xs text-slate-500 font-mono mt-1 mb-4">
                      RG: {deployment.resource_group_name}
                    </p>

                    <div className="space-y-2 border-t border-surface-border/50 pt-4">
                      <div className="flex items-center justify-between text-xs text-slate-400">
                        <span className="flex items-center gap-1.5">
                          <Activity size={12} className="text-slate-500" /> Region
                        </span>
                        <span className="font-medium text-slate-200">{deployment.region}</span>
                      </div>

                      <div className="flex items-center justify-between text-xs text-slate-400">
                        <span className="flex items-center gap-1.5">
                          <Calendar size={12} className="text-slate-500" /> Expiry
                        </span>
                        <span className="font-medium text-slate-200">
                          {deployment.expiry_date
                            ? new Date(deployment.expiry_date).toLocaleDateString()
                            : 'Never (Manual)'}
                        </span>
                      </div>

                      <div className="flex items-center justify-between text-xs text-slate-400">
                        <span className="flex items-center gap-1.5">
                          <DollarSign size={12} className="text-slate-500" /> Est Cost
                        </span>
                        <span className="font-medium text-brand-400">${deployment.estimated_daily_cost_usd.toFixed(2)}/day</span>
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-1 text-xs font-semibold text-brand-400 mt-5 group-hover:gap-2 transition-all">
                    <span>View Telemetry & Logs</span>
                    <ArrowRight size={14} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {activeTab === 'cleanup' && (
        <div className="space-y-6">
          <div className="card border-zinc-850 bg-zinc-950/20 p-5 rounded-2xl flex items-center justify-between">
            <div>
              <h3 className="text-sm font-bold text-white flex items-center gap-1.5">
                🗑️ Cleanup Recommendations
              </h3>
              <p className="text-xs text-slate-400 mt-1">
                Scan your subscriptions for orphaned public IPs, idle VMs, and unaccessed storage accounts.
              </p>
            </div>
            <div className="text-right shrink-0">
              <span className="text-slate-500 text-[10px] uppercase font-semibold">Total Estimated Waste</span>
              <p className="text-xl font-bold text-rose-450 font-mono">${cleanupTotal.toFixed(2)}/mo</p>
            </div>
          </div>

          {cleanupLoading ? (
            <div className="flex flex-col items-center justify-center py-20 gap-3 text-slate-400">
              <RefreshCw size={24} className="animate-spin text-brand-400" />
              <p className="text-xs">Scanning Azure environment...</p>
            </div>
          ) : cleanupItems.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-20 bg-surface-card/30 rounded-2xl border border-surface-border border-dashed text-center">
              <CheckCircle className="text-emerald-500 w-8 h-8 mb-3" />
              <h4 className="text-sm font-semibold text-white mb-1">Infrastructure is Optimized!</h4>
              <p className="text-xs text-slate-550 max-w-xs">
                No wasted resources or idle VMs detected in the tracked Azure resource groups.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {cleanupItems.map((item) => (
                <div key={item.id} className="p-4 bg-surface-card border border-surface-border rounded-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4 hover:border-zinc-700 transition-all">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-xs text-white font-mono">{item.resource_name}</span>
                      <span className="text-[9px] font-bold text-slate-400 uppercase bg-zinc-800 border border-zinc-700 px-2 py-0.5 rounded font-mono">
                        {item.resource_type}
                      </span>
                      <span className="text-[10px] text-slate-500 font-mono">RG: {item.resource_group}</span>
                    </div>
                    <p className="text-xs text-rose-400 font-semibold flex items-center gap-1">
                      <AlertTriangle size={12} className="text-rose-400" />
                      <span>
                        Reason: {item.reason} {item.idle_days ? `(Idle ${item.idle_days} days` : ''}
                        {item.cpu_avg_percent !== null ? `, CPU avg: ${item.cpu_avg_percent}%` : ''}
                        {item.idle_days ? ')' : ''}
                      </span>
                    </p>
                  </div>
                  <div className="flex items-center gap-5 shrink-0">
                    <div className="text-right">
                      <span className="text-[10px] text-slate-500 block uppercase font-semibold">Est. Waste</span>
                      <span className="font-bold text-rose-400 text-sm font-mono">${item.estimated_monthly_waste?.toFixed(2)}/mo</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => handleCleanupAction(item.id, 'dismissed')}
                        className="px-3.5 py-1.5 rounded-lg text-xs font-semibold text-slate-400 hover:text-white bg-surface-hover hover:bg-surface-border transition-all"
                      >
                        Dismiss
                      </button>
                      <button
                        onClick={() => handleCleanupAction(item.id, 'actioned')}
                        className="px-3.5 py-1.5 rounded-lg text-xs font-bold bg-rose-600 hover:bg-rose-500 active:bg-rose-700 text-white transition-all shadow-md"
                      >
                        Destroy
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === 'migration' && (
        <div className="space-y-6">
          <div className="card border-zinc-850 bg-zinc-950/20 p-5 rounded-2xl flex items-center justify-between">
            <div>
              <h3 className="text-sm font-bold text-white flex items-center gap-1.5">
                💡 Architecture Migrations
              </h3>
              <p className="text-xs text-slate-400 mt-1">
                Refactor running workloads to serverless or containerized services automatically.
              </p>
            </div>
            <div className="text-right shrink-0">
              <span className="text-slate-500 text-[10px] uppercase font-semibold">Projected Savings</span>
              <p className="text-xl font-bold text-emerald-400 font-mono">${migrationTotal.toFixed(2)}/mo</p>
            </div>
          </div>

          {migrationLoading ? (
            <div className="flex flex-col items-center justify-center py-20 gap-3 text-slate-400">
              <RefreshCw size={24} className="animate-spin text-brand-400" />
              <p className="text-xs">Analyzing runtime usage metrics...</p>
            </div>
          ) : migrationItems.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-20 bg-surface-card/30 rounded-2xl border border-surface-border border-dashed text-center">
              <CheckCircle className="text-emerald-500 w-8 h-8 mb-3" />
              <h4 className="text-sm font-semibold text-white mb-1">Architecture is Ideal!</h4>
              <p className="text-xs text-slate-550 max-w-xs">
                No underutilized VMs or high-cost storage tier mismatches detected.
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              {migrationItems.map((item) => {
                const isExpanded = expandedMigration === item.id
                return (
                  <div key={item.id} className="p-4 bg-surface-card border border-surface-border rounded-xl flex flex-col gap-3.5 hover:border-zinc-700 transition-all">
                    <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                      <div className="space-y-1">
                        <h4 className="font-bold text-xs text-white">
                          Workload: <span className="font-mono text-brand-400">{item.current_resource}</span>
                        </h4>
                        <div className="flex flex-wrap gap-2 text-slate-400 text-xs items-center">
                          <span>Current cost: <span className="font-semibold text-slate-350">${item.current_cost_monthly}/mo</span></span>
                          <span>→</span>
                          <span className="text-emerald-450 font-bold bg-emerald-950/20 px-2 py-0.5 rounded border border-emerald-900/30">
                            Migrate to {item.suggested_resource} {item.suggested_cost_monthly ? `($${item.suggested_cost_monthly}/mo)` : ''}
                          </span>
                        </div>
                      </div>
                      <div className="flex items-center gap-4 shrink-0">
                        <div className="text-right">
                          <span className="text-[10px] text-slate-500 block uppercase font-semibold">Est. Saving</span>
                          <span className="font-bold text-emerald-400 text-sm font-mono">${item.estimated_monthly_saving?.toFixed(2)}/mo</span>
                        </div>
                        <span className={`text-[9px] font-bold px-2 py-0.5 rounded uppercase font-mono ${
                          item.effort_level.toLowerCase() === 'low'
                            ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                            : item.effort_level.toLowerCase() === 'medium'
                            ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20'
                            : 'bg-rose-500/10 text-rose-400 border border-rose-500/20'
                        }`}>
                          Effort: {item.effort_level}
                        </span>
                      </div>
                    </div>

                    <div className="text-xs text-slate-300 leading-relaxed bg-zinc-950/20 p-3 rounded-lg border border-zinc-800/40">
                      <p className="font-semibold text-white mb-1">Architecture Recommendation:</p>
                      <p>{item.reason}</p>
                    </div>

                    {isExpanded && item.migration_steps && item.migration_steps.length > 0 && (
                      <div className="text-xs text-slate-400 bg-surface border border-surface-border p-3.5 rounded-lg space-y-2 animate-fade-in font-mono">
                        <p className="font-bold text-white uppercase text-[9px] tracking-wider">Step-by-step Refactoring Plan:</p>
                        <ol className="list-decimal list-inside space-y-1.5 pl-1">
                          {item.migration_steps.map((stepStr, idx) => (
                            <li key={idx} className="leading-relaxed">{stepStr}</li>
                          ))}
                        </ol>
                      </div>
                    )}

                    <div className="flex items-center justify-between border-t border-surface-border/50 pt-3 mt-1 text-xs">
                      <button
                        onClick={() => setExpandedMigration(isExpanded ? null : item.id)}
                        className="text-brand-400 hover:text-brand-300 font-semibold flex items-center gap-1"
                      >
                        {isExpanded ? 'Hide migration steps' : 'View migration steps'}
                      </button>
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => handleMigrationAction(item.id, 'dismissed')}
                          className="px-3.5 py-1.5 rounded-lg font-semibold text-slate-400 hover:text-white bg-surface-hover hover:bg-surface-border transition-all"
                        >
                          Dismiss
                        </button>
                        <button
                          onClick={() => handleMigrationAction(item.id, 'actioned')}
                          className="px-3.5 py-1.5 rounded-lg font-bold bg-zinc-100 hover:bg-white text-zinc-900 transition-all shadow-md"
                        >
                          Apply Migration
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </Layout>
  )
}
