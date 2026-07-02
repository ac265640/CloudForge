import { useState } from 'react'
import Layout from '../components/Layout/Layout'
import { analyzeResourceGroup } from '../services/api'
import toast from 'react-hot-toast'
import {
  Search, RefreshCw, Server, Cpu, HardDrive, Wifi, AlertTriangle,
  CheckCircle2, XCircle, TrendingDown, DollarSign, Lock
} from 'lucide-react'

interface ResourceEntry {
  name: string
  type: string
  location: string
  vm_size: string | null
  os_type: string | null
  open_ports: number[]
  inferred_use: string
  cpu_avg_7d: number | null
  memory_avg_7d: number | null
  estimated_monthly_cost: number
  health: 'healthy' | 'warning' | 'critical' | 'unknown'
  optimization: string | null
  resource_id: string
}

interface AnalysisResult {
  resource_group: string
  subscription_id: string
  resources: ResourceEntry[]
  total_estimated_monthly_cost: number
  optimization_count: number
  error?: string
}

const HEALTH_CONFIG = {
  healthy:  { color: 'text-emerald-400', bg: 'bg-emerald-500/10 border-emerald-500/20', icon: CheckCircle2, label: 'Healthy' },
  warning:  { color: 'text-amber-400',   bg: 'bg-amber-500/10 border-amber-500/20',   icon: AlertTriangle, label: 'Warning' },
  critical: { color: 'text-rose-400',    bg: 'bg-rose-500/10 border-rose-500/20',     icon: XCircle,       label: 'Critical' },
  unknown:  { color: 'text-slate-400',   bg: 'bg-slate-500/10 border-slate-500/20',   icon: Server,        label: 'Unknown' },
}

const PORT_COLORS: Record<number, string> = {
  22:    'bg-slate-700 text-slate-300',
  3389:  'bg-sky-900/60 text-sky-400',
  80:    'bg-blue-900/60 text-blue-400',
  443:   'bg-emerald-900/60 text-emerald-400',
  1433:  'bg-orange-900/60 text-orange-400',
  3306:  'bg-orange-900/60 text-orange-300',
  5432:  'bg-indigo-900/60 text-indigo-400',
  6379:  'bg-red-900/60 text-red-400',
  27017: 'bg-green-900/60 text-green-400',
  8080:  'bg-purple-900/60 text-purple-400',
  9200:  'bg-amber-900/60 text-amber-400',
}

function PortBadge({ port }: { port: number }) {
  const cls = PORT_COLORS[port] || 'bg-zinc-800 text-zinc-400'
  return (
    <span className={`inline-block px-2 py-0.5 rounded text-[10px] font-mono font-bold ${cls}`}>
      :{port}
    </span>
  )
}

function CpuBar({ value }: { value: number | null }) {
  if (value === null) return <span className="text-slate-600 text-xs">—</span>
  const color = value < 5 ? 'bg-rose-500' : value > 80 ? 'bg-amber-500' : 'bg-emerald-500'
  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-1.5 bg-surface rounded-full overflow-hidden">
        <div className={`h-full rounded-full transition-all ${color}`} style={{ width: `${Math.min(value, 100)}%` }} />
      </div>
      <span className={`text-xs font-mono ${value < 5 ? 'text-rose-400' : value > 80 ? 'text-amber-400' : 'text-slate-300'}`}>
        {value.toFixed(1)}%
      </span>
    </div>
  )
}

function ResourceCard({ resource }: { resource: ResourceEntry }) {
  const health = HEALTH_CONFIG[resource.health] || HEALTH_CONFIG.unknown
  const HealthIcon = health.icon

  return (
    <div className={`rounded-2xl border p-5 transition-all duration-300 ${health.bg} hover:scale-[1.01]`}>
      {/* Header */}
      <div className="flex items-start justify-between gap-3 mb-4">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-surface-card border border-surface-border flex items-center justify-center shrink-0">
            <Server size={16} className="text-brand-400" />
          </div>
          <div>
            <h3 className="text-sm font-bold text-white leading-tight">{resource.name}</h3>
            <p className="text-[10px] text-slate-500 mt-0.5 font-mono">{resource.vm_size || resource.type}</p>
          </div>
        </div>
        <span className={`flex items-center gap-1 text-[10px] font-bold px-2.5 py-1 rounded-full border ${health.bg} ${health.color}`}>
          <HealthIcon size={11} />
          {health.label}
        </span>
      </div>

      {/* Inferred use + ports */}
      <div className="mb-3">
        <p className="text-[10px] text-slate-500 uppercase font-semibold tracking-wider mb-1.5">Inferred Purpose</p>
        <p className="text-xs text-slate-300 font-medium">{resource.inferred_use}</p>
        {resource.open_ports.length > 0 && (
          <div className="flex flex-wrap gap-1 mt-2">
            {resource.open_ports.map(p => <PortBadge key={p} port={p} />)}
          </div>
        )}
      </div>

      {/* Metrics */}
      <div className="space-y-2 border-t border-surface-border/40 pt-3 mb-3">
        <div className="flex items-center gap-2">
          <Cpu size={11} className="text-slate-500 shrink-0" />
          <span className="text-[10px] text-slate-500 w-16 shrink-0">CPU avg (7d)</span>
          <CpuBar value={resource.cpu_avg_7d} />
        </div>
        {resource.memory_avg_7d !== null && (
          <div className="flex items-center gap-2">
            <HardDrive size={11} className="text-slate-500 shrink-0" />
            <span className="text-[10px] text-slate-500 w-16 shrink-0">Memory</span>
            <span className="text-xs text-slate-400">
              {resource.memory_avg_7d !== null
                ? `${(resource.memory_avg_7d / (1024 ** 3)).toFixed(1)} GB avail`
                : '—'}
            </span>
          </div>
        )}
        <div className="flex items-center justify-between">
          <span className="flex items-center gap-1 text-[10px] text-slate-500">
            <DollarSign size={10} />
            Est. monthly cost
          </span>
          <span className="text-sm font-bold text-brand-400">${resource.estimated_monthly_cost.toFixed(2)}/mo</span>
        </div>
      </div>

      {/* Optimization hint */}
      {resource.optimization && (
        <div className="flex items-start gap-2 p-2.5 rounded-xl bg-amber-950/40 border border-amber-500/20">
          <TrendingDown size={12} className="text-amber-400 shrink-0 mt-0.5" />
          <p className="text-[11px] text-amber-300 leading-relaxed">{resource.optimization}</p>
        </div>
      )}
    </div>
  )
}

export default function ResourceGroupAnalyzer() {
  const [rgName, setRgName] = useState('')
  const [subscriptionId, setSubscriptionId] = useState('')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<AnalysisResult | null>(null)

  const handleAnalyze = async () => {
    if (!rgName.trim()) {
      toast.error('Resource group name is required')
      return
    }
    setLoading(true)
    setResult(null)
    try {
      const res = await analyzeResourceGroup({
        resource_group_name: rgName.trim(),
        subscription_id: subscriptionId.trim() || undefined,
      })
      setResult(res.data)
      if (res.data.error) {
        toast.error(res.data.error)
      } else if (res.data.resources.length === 0) {
        toast('No resources found in this resource group.', { icon: '📭' })
      } else {
        toast.success(`Found ${res.data.resources.length} resources`)
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Analysis failed'
      toast.error(msg)
    } finally {
      setLoading(false)
    }
  }

  const totalOptimizations = result?.optimization_count ?? 0
  const totalCost = result?.total_estimated_monthly_cost ?? 0

  return (
    <Layout
      title="Resource Group Analyzer"
      subtitle="Scan an Azure Resource Group to map resources, infer usage from open ports, and surface optimizations"
    >
      {/* ── Input panel ─────────────────────────────────────────────────────── */}
      <div className="rounded-2xl border border-surface-border bg-surface-card p-6 mb-6">
        <div className="flex flex-col sm:flex-row gap-3 items-end">
          <div className="flex-1">
            <label className="label mb-1.5 block" htmlFor="rg-name-input">
              Resource Group Name *
            </label>
            <div className="relative">
              <Search size={14} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500" />
              <input
                id="rg-name-input"
                className="input pl-9"
                placeholder="prod-rg-eastus"
                value={rgName}
                onChange={e => setRgName(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && handleAnalyze()}
              />
            </div>
          </div>
          <div className="flex-1">
            <label className="label mb-1.5 block" htmlFor="sub-id-input">
              Subscription ID <span className="text-slate-600">(optional — uses default)</span>
            </label>
            <input
              id="sub-id-input"
              className="input"
              placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
              value={subscriptionId}
              onChange={e => setSubscriptionId(e.target.value)}
            />
          </div>
          <button
            id="analyze-btn"
            onClick={handleAnalyze}
            disabled={loading || !rgName.trim()}
            className="btn-primary shrink-0 flex items-center gap-2"
          >
            {loading ? (
              <><RefreshCw size={15} className="animate-spin" /> Scanning…</>
            ) : (
              <><Search size={15} /> Analyze</>
            )}
          </button>
        </div>

        <div className="mt-4 flex items-start gap-2 text-xs text-slate-500">
          <Lock size={12} className="shrink-0 mt-0.5 text-slate-600" />
          <span>
            Requires <code className="font-mono text-slate-400">AZURE_TENANT_ID</code>,{' '}
            <code className="font-mono text-slate-400">AZURE_CLIENT_ID</code> and{' '}
            <code className="font-mono text-slate-400">AZURE_CLIENT_SECRET</code> to be configured.
            Without credentials, the scan returns an empty result.
          </span>
        </div>
      </div>

      {/* ── Results header ────────────────────────────────────────────────── */}
      {result && (
        <>
          <div className="flex flex-wrap items-center gap-4 mb-6">
            <div className="flex-1 min-w-0">
              <h2 className="text-lg font-bold text-white truncate">
                📦 {result.resource_group}
              </h2>
              {result.subscription_id && (
                <p className="text-xs text-slate-500 font-mono mt-0.5 truncate">
                  Subscription: {result.subscription_id}
                </p>
              )}
            </div>

            {/* KPI chips */}
            <div className="flex items-center gap-3 shrink-0 flex-wrap">
              <div className="px-4 py-2 rounded-xl bg-surface-card border border-surface-border text-center">
                <p className="text-[10px] text-slate-500 uppercase font-semibold">Resources</p>
                <p className="text-lg font-bold text-white">{result.resources.length}</p>
              </div>
              <div className="px-4 py-2 rounded-xl bg-surface-card border border-surface-border text-center">
                <p className="text-[10px] text-slate-500 uppercase font-semibold">Monthly Cost</p>
                <p className="text-lg font-bold text-brand-400">${totalCost.toFixed(2)}</p>
              </div>
              {totalOptimizations > 0 && (
                <div className="px-4 py-2 rounded-xl bg-amber-950/40 border border-amber-500/30 text-center">
                  <p className="text-[10px] text-amber-500 uppercase font-semibold">Optimizations</p>
                  <p className="text-lg font-bold text-amber-400">{totalOptimizations}</p>
                </div>
              )}
            </div>
          </div>

          {/* ── Resource grid ──────────────────────────────────────────────── */}
          {result.resources.length > 0 ? (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {result.resources.map(r => (
                <ResourceCard key={r.resource_id} resource={r} />
              ))}
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center py-20 bg-surface-card/30 rounded-2xl border border-dashed border-surface-border text-center">
              <Wifi size={32} className="text-slate-600 mb-3" />
              <h4 className="text-sm font-semibold text-white mb-1">
                {result.error ? 'Azure credentials not configured' : 'No resources found'}
              </h4>
              <p className="text-xs text-slate-500 max-w-sm">
                {result.error
                  ? result.error
                  : 'This resource group exists but contains no VMs or networking resources visible to the scanner.'}
              </p>
            </div>
          )}
        </>
      )}

      {/* ── Empty state ────────────────────────────────────────────────────── */}
      {!result && !loading && (
        <div className="flex flex-col items-center justify-center py-24 bg-surface-card/20 rounded-2xl border border-dashed border-surface-border text-center">
          <Server size={36} className="text-slate-700 mb-4" />
          <h4 className="text-sm font-semibold text-white mb-2">Enter a Resource Group to begin</h4>
          <p className="text-xs text-slate-500 max-w-sm">
            The analyzer will scan every VM in the group, map open ports to inferred purposes,
            fetch 7-day CPU metrics, and surface cost-saving recommendations.
          </p>
        </div>
      )}
    </Layout>
  )
}
