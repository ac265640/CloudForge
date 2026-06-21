import { useState, useEffect, useRef } from 'react'
import Layout from '../components/Layout/Layout'
import {
  Server, Calendar, Activity, Terminal,
  ExternalLink, Play, Trash2, ArrowLeft, RefreshCw, CheckCircle2
} from 'lucide-react'
import { useParams, Link } from 'react-router-dom'
import { getDeployment, triggerDeployment, triggerDestroy, updateExpiry } from '../services/api'
import toast from 'react-hot-toast'

interface Deployment {
  id: string
  request_id: string
  project_name: string
  environment: string
  region: string
  resource_group_name: string
  status: string
  github_branch: string | null
  github_pr_url: string | null
  plain_english_receipt: string | null
  provisioned_resources: Record<string, string> | null
  expiry_date: string | null
  estimated_daily_cost_usd: number
  created_at: string
  deployed_at: string | null
}

export default function DeploymentDetail() {
  const { id } = useParams<{ id: string }>()
  const [deployment, setDeployment] = useState<Deployment | null>(null)
  const [loading, setLoading] = useState(true)
  const [logs, setLogs] = useState<string>('')
  const [triggering, setTriggering] = useState(false)
  const [destroying, setDestroying] = useState(false)
  const [updatingDate, setUpdatingDate] = useState(false)
  const [newExpiryDate, setNewExpiryDate] = useState('')

  const logsEndRef = useRef<HTMLDivElement>(null)
  const eventSourceRef = useRef<EventSource | null>(null)

  const fetchDetails = async () => {
    if (!id) return
    try {
      const res = await getDeployment(id)
      setDeployment(res.data)
      if (res.data.terraform_logs) {
        setLogs(res.data.terraform_logs)
      }
      if (res.data.expiry_date) {
        setNewExpiryDate(res.data.expiry_date.split('T')[0])
      }
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to fetch details'
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }

  // ── Establish SSE Log Connection ──────────────────────────────────────────
  const startLogStream = () => {
    if (!id) return
    if (eventSourceRef.current) {
      eventSourceRef.current.close()
    }

    const apiUrl = import.meta.env.VITE_API_URL ?? 'http://localhost:8001'
    const token = sessionStorage.getItem('access_token')
    const url = token ? `${apiUrl}/deployments/${id}/logs?token=${encodeURIComponent(token)}` : `${apiUrl}/deployments/${id}/logs`
    const es = new EventSource(url)
    eventSourceRef.current = es

    es.onmessage = (event) => {
      if (event.data === '[DONE]') {
        es.close()
        fetchDetails()
        toast.success('Terraform run completed!')
      } else if (event.data.startsWith('[ERROR]')) {
        setLogs((prev) => prev + '\n' + event.data)
        es.close()
        fetchDetails()
        toast.error('Execution encountered an error')
      } else {
        setLogs((prev) => (prev ? prev + '\n' + event.data : event.data))
      }
    }

    es.onerror = () => {
      logger.error('Log stream connection lost.')
      es.close()
    }
  }

  // Keep logs element scrolled to bottom
  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [logs])

  useEffect(() => {
    fetchDetails()

    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close()
      }
    }
  }, [id])

  // Automatically start log stream if currently running, queued, or decommissioning
  useEffect(() => {
    if (
      deployment &&
      (deployment.status === 'running' ||
        deployment.status === 'queued' ||
        deployment.status === 'decommissioning')
    ) {
      startLogStream()
    }
  }, [deployment?.status])

  // ── Actions ───────────────────────────────────────────────────────────────
  const handleTrigger = async () => {
    if (!id) return
    setTriggering(true)
    setLogs('') // Clear logs for new run
    try {
      const res = await triggerDeployment(id)
      toast.success(res.data.message || 'Deployment triggered!')
      fetchDetails()
      if (!res.data.approval_required) {
        startLogStream()
      }
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to trigger deployment'
      toast.error(message)
    } finally {
      setTriggering(false)
    }
  }

  const handleDestroy = async () => {
    if (!id) return
    if (!window.confirm('Are you sure you want to decommission this deployment and destroy all Azure resources?')) return
    setDestroying(true)
    try {
      await triggerDestroy(id)
      toast.success('Decommission triggered successfully!')
      fetchDetails()
      startLogStream()
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to decommission'
      toast.error(message)
    } finally {
      setDestroying(false)
    }
  }

  const handleUpdateExpiry = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!id) return
    setUpdatingDate(true)
    try {
      await updateExpiry(id, newExpiryDate ? newExpiryDate : null)
      toast.success('Expiry date updated!')
      fetchDetails()
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to update expiry'
      toast.error(message)
    } finally {
      setUpdatingDate(false)
    }
  }

  if (loading) {
    return (
      <Layout title="Deployment Details" subtitle="Loading telemetry...">
        <div className="flex flex-col items-center justify-center py-32 gap-3 text-slate-400">
          <RefreshCw size={24} className="animate-spin text-brand-400" />
          <p className="text-sm">Fetching telemetry details...</p>
        </div>
      </Layout>
    )
  }

  if (!deployment) {
    return (
      <Layout title="Deployment Details" subtitle="Error">
        <div className="flex flex-col items-center justify-center py-24 gap-4 text-center">
          <p className="text-white">Deployment record not found.</p>
          <Link to="/dashboard" className="btn-secondary py-2 px-4 text-xs font-semibold">
            Back to Dashboard
          </Link>
        </div>
      </Layout>
    )
  }

  return (
    <Layout
      title={deployment.project_name}
      subtitle={`Deployment ID: ${deployment.id}`}
    >
      <div className="flex justify-between items-center mb-6">
        <Link to="/dashboard" className="btn-secondary text-xs flex items-center gap-1.5 py-2 px-3">
          <ArrowLeft size={14} /> Back to Dashboard
        </Link>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
        {/* ── Left Column: Metadata & Controls ────────────────────────────────── */}
        <div className="lg:col-span-1 space-y-6">
          <div className="card space-y-4">
            <h3 className="text-sm font-semibold text-white border-b border-surface-border/50 pb-2 flex items-center gap-2">
              <Server size={14} className="text-brand-400" /> Overview
            </h3>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <p className="text-[10px] text-slate-500 uppercase font-semibold">Environment</p>
                <p className="text-sm font-medium text-slate-200 uppercase font-mono">{deployment.environment}</p>
              </div>
              <div>
                <p className="text-[10px] text-slate-500 uppercase font-semibold">Status</p>
                <p className="text-sm font-medium text-slate-200 capitalize">{deployment.status.replace('_', ' ')}</p>
              </div>
              <div>
                <p className="text-[10px] text-slate-500 uppercase font-semibold">Region</p>
                <p className="text-sm font-medium text-slate-200">{deployment.region}</p>
              </div>
              <div>
                <p className="text-[10px] text-slate-500 uppercase font-semibold">Daily Cost</p>
                <p className="text-sm font-semibold text-brand-400">${deployment.estimated_daily_cost_usd.toFixed(2)} USD</p>
              </div>
            </div>

            <div className="space-y-1 pt-2 border-t border-surface-border/50">
              <p className="text-[10px] text-slate-500 uppercase font-semibold">Resource Group</p>
              <p className="text-xs font-mono text-slate-300 bg-surface/50 px-2.5 py-1.5 rounded border border-surface-border/30">
                {deployment.resource_group_name}
              </p>
            </div>

            {deployment.github_pr_url && (
              <div className="pt-2">
                <a
                  href={deployment.github_pr_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="w-full btn-secondary text-xs flex items-center justify-center gap-1.5 py-2"
                >
                  🐙 View GitHub Pull Request <ExternalLink size={12} />
                </a>
              </div>
            )}
          </div>

          {/* ── Expiry / Extend Date ────────────────────────────────────────── */}
          <div className="card space-y-4">
            <h3 className="text-sm font-semibold text-white border-b border-surface-border/50 pb-2 flex items-center gap-2">
              <Calendar size={14} className="text-brand-400" /> Auto-Destroy Schedule
            </h3>
            <p className="text-xs text-slate-400">
              Resources are automatically decommissioned on the expiry date. Set empty to keep manually.
            </p>

            <form onSubmit={handleUpdateExpiry} className="flex gap-2">
              <input
                type="date"
                className="input py-2 flex-1 text-xs text-slate-300"
                value={newExpiryDate}
                onChange={(e) => setNewExpiryDate(e.target.value)}
              />
              <button
                type="submit"
                disabled={updatingDate}
                className="btn-secondary py-2 px-3 text-xs shrink-0 font-semibold"
              >
                {updatingDate ? 'Saving...' : 'Update'}
              </button>
            </form>
          </div>

          {/* ── Controls ────────────────────────────────────────────────────── */}
          <div className="card space-y-3">
            <h3 className="text-sm font-semibold text-white border-b border-surface-border/50 pb-2">
              Actions
            </h3>

            {deployment.status === 'pending' || deployment.status === 'failed' || deployment.status === 'rejected' ? (
              <button
                onClick={handleTrigger}
                disabled={triggering}
                className="w-full btn-primary flex items-center justify-center gap-2 py-2.5 text-xs font-semibold"
              >
                {triggering ? (
                  <>
                    <RefreshCw size={14} className="animate-spin" /> Triggering...
                  </>
                ) : (
                  <>
                    <Play size={14} /> Trigger Deployment
                  </>
                )}
              </button>
            ) : null}

            {deployment.status !== 'destroyed' &&
            deployment.status !== 'pending_approval' &&
            deployment.status !== 'pending_decommission_approval' &&
            deployment.status !== 'decommissioning' &&
            deployment.status !== 'queued' &&
            deployment.status !== 'running' ? (
              <button
                onClick={handleDestroy}
                disabled={destroying}
                className="w-full py-2.5 px-4 rounded-xl font-semibold border border-rose-500/20 bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 transition-colors flex items-center justify-center gap-2 text-xs"
              >
                {destroying ? (
                  <>
                    <RefreshCw size={14} className="animate-spin" /> Decommissioning...
                  </>
                ) : (
                  <>
                    <Trash2 size={14} /> Decommission Resources
                  </>
                )}
              </button>
            ) : null}

            {deployment.status === 'pending_approval' && (
              <div className="bg-amber-950/20 border border-amber-500/20 rounded-xl p-3 text-xs text-amber-400 flex items-start gap-2">
                <Activity size={16} className="shrink-0 mt-0.5 animate-pulse" />
                <div>
                  <p className="font-semibold">Pending Approval</p>
                  <p className="mt-1 text-slate-400">
                    This production request is gated. Use the links sent to Microsoft Teams to Approve/Reject this job.
                  </p>
                </div>
              </div>
            )}

            {deployment.status === 'pending_decommission_approval' && (
              <div className="bg-rose-950/20 border border-rose-500/20 rounded-xl p-3 text-xs text-rose-400 flex items-start gap-2">
                <Activity size={16} className="shrink-0 mt-0.5 animate-pulse" />
                <div>
                  <p className="font-semibold">Pending Decommission Approval</p>
                  <p className="mt-1 text-slate-400">
                    This production decommission request is gated. Use the links sent to Microsoft Teams to Approve/Reject resource destruction.
                  </p>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* ── Right Column: AI Receipt & Provisioned Resources ────────────────── */}
        <div className="lg:col-span-2 space-y-6 flex flex-col">
          {/* AI Plain English Receipt */}
          <div className="card space-y-4 flex-1">
            <h3 className="text-sm font-semibold text-white border-b border-surface-border/50 pb-2 flex items-center gap-2">
              <CheckCircle2 size={14} className="text-emerald-400" /> Human-Readable Summary
            </h3>

            {deployment.plain_english_receipt ? (
              <p className="text-xs text-slate-300 leading-relaxed font-sans whitespace-pre-line bg-surface/50 p-4 rounded-xl border border-surface-border/30">
                {deployment.plain_english_receipt}
              </p>
            ) : deployment.status === 'success' ? (
              <p className="text-xs text-slate-500 italic">Generating plain English receipt...</p>
            ) : (
              <p className="text-xs text-slate-500 italic">
                Summary receipt will be generated automatically upon successful deployment execution.
              </p>
            )}
          </div>

          {/* Provisioned Resources Detail Table */}
          <div className="card space-y-4">
            <h3 className="text-sm font-semibold text-white border-b border-surface-border/50 pb-2 flex items-center gap-2">
              <Server size={14} className="text-brand-400" /> Provisioned Outputs
            </h3>

            {deployment.provisioned_resources && Object.keys(deployment.provisioned_resources).length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs text-slate-400 font-mono">
                  <thead>
                    <tr className="border-b border-surface-border/50 text-[10px] text-slate-500 uppercase tracking-wider">
                      <th className="pb-2">Output Name</th>
                      <th className="pb-2">Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(deployment.provisioned_resources).map(([key, val]) => (
                      <tr key={key} className="border-b border-surface-border/30 last:border-0">
                        <td className="py-2.5 font-medium text-slate-300 pr-4">{key}</td>
                        <td className="py-2.5 text-slate-400 max-w-md break-all">{val}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-slate-500 italic">
                No active provisioned outputs. Outputs appear after Terraform apply completes successfully.
              </p>
            )}
          </div>
        </div>
      </div>

      {/* ── Bottom Section: Real-Time Streaming logs ─────────────────────────── */}
      <div className="card space-y-3">
        <div className="flex items-center justify-between border-b border-surface-border/50 pb-2">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Terminal size={14} className="text-brand-400" /> Execution Logs
          </h3>
          {(deployment.status === 'running' || deployment.status === 'queued') && (
            <span className="flex items-center gap-1.5 text-xs text-brand-400">
              <RefreshCw size={12} className="animate-spin" /> Streaming Logs...
            </span>
          )}
        </div>

        <div className="font-mono text-xs text-slate-300 bg-slate-950 p-4 rounded-xl border border-slate-900 h-80 overflow-y-auto whitespace-pre-wrap select-text leading-relaxed">
          {logs || 'Waiting for execution to start...'}
          <div ref={logsEndRef} />
        </div>
      </div>
    </Layout>
  )
}
const logger = { error: console.error }
