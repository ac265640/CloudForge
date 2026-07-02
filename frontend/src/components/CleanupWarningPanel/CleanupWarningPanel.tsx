import { useState, useEffect } from 'react'
import { getCleanupRecommendations, updateCleanupStatus } from '../../services/api'
import { Loader2, AlertTriangle, Trash2, Check } from 'lucide-react'
import toast from 'react-hot-toast'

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
}

interface CleanupWarningPanelProps {
  onComplete: () => void
  onSkip: () => void
}

export default function CleanupWarningPanel({
  onComplete,
  onSkip,
}: CleanupWarningPanelProps) {
  const [items, setItems] = useState<CleanupItem[]>([])
  const [loading, setLoading] = useState(true)
  const [actioningId, setActioningId] = useState<string | null>(null)
  const [actionedIds, setActionedIds] = useState<Set<string>>(new Set())

  const fetchCleanupItems = async () => {
    setLoading(true)
    try {
      const res = await getCleanupRecommendations()
      // Filter out already actioned items
      const pending = (res.data.recommendations || []).filter(
        (item: CleanupItem) => item.status === 'pending'
      )
      setItems(pending)
    } catch (err) {
      console.error('Failed to load cleanup recommendations', err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchCleanupItems()
  }, [])

  const handleDecommission = async (id: string) => {
    setActioningId(id)
    try {
      await updateCleanupStatus(id, 'actioned')
      toast.success('Resource decommissioning initiated!')
      setActionedIds(prev => new Set([...prev, id]))
      // Remove from list after a short delay
      setTimeout(() => {
        setItems(prev => prev.filter(item => item.id !== id))
      }, 1000)
    } catch (err) {
      console.error('Failed to decommission resource', err)
      toast.error('Decommission action failed')
    } finally {
      setActioningId(null)
    }
  }

  const handleDismiss = async (id: string) => {
    try {
      await updateCleanupStatus(id, 'dismissed')
      toast.success('Recommendation dismissed')
      setItems(prev => prev.filter(item => item.id !== id))
    } catch (err) {
      console.error('Failed to dismiss recommendation', err)
      toast.error('Dismiss action failed')
    }
  }

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-12 gap-3 text-slate-400">
        <Loader2 className="animate-spin text-brand-400" size={24} />
        <p className="text-xs">Scanning subscription for idle resources...</p>
      </div>
    )
  }

  const totalWaste = items.reduce((sum, item) => sum + item.estimated_monthly_waste, 0)

  return (
    <div className="space-y-4 animate-fade-in">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <Trash2 className="text-rose-400 w-4 h-4 shrink-0" />
          <h4 className="text-xs font-bold text-slate-300 uppercase tracking-wider">
            Stage 3: Deletion & Cleanup Check
          </h4>
        </div>
        {items.length > 0 && (
          <span className="text-[10px] bg-rose-500/10 text-rose-400 border border-rose-500/20 px-2 py-0.5 rounded font-bold font-mono">
            Wasting ~${totalWaste.toFixed(2)}/mo
          </span>
        )}
      </div>

      {items.length === 0 ? (
        <div className="p-4 rounded-xl border border-dashed border-emerald-500/20 bg-emerald-500/5 text-center space-y-2">
          <div className="w-8 h-8 rounded-full bg-emerald-500/10 flex items-center justify-center mx-auto text-emerald-400">
            <Check size={16} />
          </div>
          <p className="text-xs text-emerald-400 font-semibold">Infrastructure is fully optimized!</p>
          <p className="text-[11px] text-slate-400">
            No wasted or idle resources detected in this subscription.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          <p className="text-[11px] text-slate-400">
            We detected active resources that are idle or unused. Decommission them now to free up credits before deployment:
          </p>
          <div className="space-y-2 max-h-[30vh] overflow-y-auto pr-1">
            {items.map(item => {
              const isActioning = actioningId === item.id
              const isActioned = actionedIds.has(item.id)
              
              return (
                <div
                  key={item.id}
                  className={`p-3 rounded-xl border transition-all flex items-start justify-between gap-3 ${
                    isActioned
                      ? 'border-emerald-500/20 bg-emerald-950/10 opacity-70'
                      : 'border-surface-border bg-surface'
                  }`}
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="text-xs font-bold text-white font-mono">{item.resource_name}</span>
                      <span className="text-[9px] bg-zinc-800 border border-zinc-700 text-slate-400 px-1.5 py-0.5 rounded font-mono uppercase">
                        {item.resource_type}
                      </span>
                    </div>
                    <p className="text-[11px] text-rose-400 font-medium flex items-center gap-1">
                      <AlertTriangle size={11} className="text-rose-400 shrink-0" />
                      <span>
                        Reason: {item.reason} {item.idle_days ? `(${item.idle_days}d idle)` : ''}
                        {item.cpu_avg_percent !== null ? ` (CPU avg: ${item.cpu_avg_percent}%)` : ''}
                      </span>
                    </p>
                  </div>
                  
                  <div className="flex items-center gap-3 shrink-0">
                    <div className="text-right mr-1">
                      <span className="text-[9px] text-slate-500 block uppercase font-semibold">Cost Waste</span>
                      <span className="text-xs font-bold text-rose-400 font-mono">${item.estimated_monthly_waste.toFixed(2)}/mo</span>
                    </div>

                    {!isActioned ? (
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleDismiss(item.id)}
                          className="px-2 py-1 rounded text-[10px] font-semibold text-slate-400 hover:text-white bg-zinc-800 hover:bg-zinc-750 transition-all"
                        >
                          Dismiss
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDecommission(item.id)}
                          disabled={isActioning}
                          className="px-2 py-1 rounded text-[10px] font-bold bg-rose-600 hover:bg-rose-500 text-white flex items-center gap-1 transition-all"
                        >
                          {isActioning ? (
                            <Loader2 className="animate-spin" size={10} />
                          ) : (
                            <Trash2 size={10} />
                          )}
                          Clean
                        </button>
                      </div>
                    ) : (
                      <span className="text-[10px] text-emerald-400 font-bold flex items-center gap-1">
                        <Check size={12} /> Cleaned
                      </span>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      <div className="flex justify-end gap-2 pt-4 border-t border-surface-border/50">
        <button
          type="button"
          onClick={onSkip}
          className="btn-secondary text-xs py-1.5 px-3.5"
        >
          {items.length === 0 ? 'Continue' : 'Skip Cleanup'}
        </button>
        <button
          type="button"
          onClick={onComplete}
          className="btn-primary text-xs py-1.5 px-3.5"
        >
          Continue
        </button>
      </div>
    </div>
  )
}
