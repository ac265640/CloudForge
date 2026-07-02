import { useState, useEffect } from 'react'
import { getMigrationSuggestions, updateMigrationStatus } from '../../services/api'
import { Loader2, Sparkles, Check, ChevronDown, ChevronUp } from 'lucide-react'
import toast from 'react-hot-toast'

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
}

interface MigrationWarningPanelProps {
  onComplete: () => void
  onSkip: () => void
}

export default function MigrationWarningPanel({
  onComplete,
  onSkip,
}: MigrationWarningPanelProps) {
  const [items, setItems] = useState<MigrationItem[]>([])
  const [loading, setLoading] = useState(true)
  const [actioningId, setActioningId] = useState<string | null>(null)
  const [actionedIds, setActionedIds] = useState<Set<string>>(new Set())
  const [expandedId, setExpandedId] = useState<string | null>(null)

  const fetchMigrationSuggestions = async () => {
    setLoading(true)
    try {
      const res = await getMigrationSuggestions()
      // Filter out already actioned suggestions
      const pending = (res.data.suggestions || []).filter(
        (item: MigrationItem) => item.status === 'pending'
      )
      setItems(pending)
    } catch (err) {
      console.error('Failed to load migration suggestions', err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchMigrationSuggestions()
  }, [])

  const handleApply = async (id: string) => {
    setActioningId(id)
    try {
      await updateMigrationStatus(id, 'actioned')
      toast.success('Migration request submitted!')
      setActionedIds(prev => new Set([...prev, id]))
      // Remove from list after a short delay
      setTimeout(() => {
        setItems(prev => prev.filter(item => item.id !== id))
      }, 1000)
    } catch (err) {
      console.error('Failed to apply migration', err)
      toast.error('Migration action failed')
    } finally {
      setActioningId(null)
    }
  }

  const handleDismiss = async (id: string) => {
    try {
      await updateMigrationStatus(id, 'dismissed')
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
        <p className="text-xs">Analyzing telemetry for architecture migrations...</p>
      </div>
    )
  }

  const totalSaving = items.reduce((sum, item) => sum + (item.estimated_monthly_saving || 0), 0)

  return (
    <div className="space-y-4 animate-fade-in">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <Sparkles className="text-brand-350 w-4 h-4 shrink-0" />
          <h4 className="text-xs font-bold text-slate-300 uppercase tracking-wider">
            Stage 4: Architecture Migration Layer
          </h4>
        </div>
        {items.length > 0 && (
          <span className="text-[10px] bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 px-2 py-0.5 rounded font-bold font-mono">
            Save ~${totalSaving.toFixed(2)}/mo
          </span>
        )}
      </div>

      {items.length === 0 ? (
        <div className="p-4 rounded-xl border border-dashed border-emerald-500/20 bg-emerald-500/5 text-center space-y-2">
          <div className="w-8 h-8 rounded-full bg-emerald-500/10 flex items-center justify-center mx-auto text-emerald-400">
            <Check size={16} />
          </div>
          <p className="text-xs text-emerald-400 font-semibold">Deployments are fully optimized!</p>
          <p className="text-[11px] text-slate-400">
            No architecture downgrades or serverless migration recommendations available.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          <p className="text-[11px] text-slate-400">
            We analyzed your running deployments and found cost-saving architecture optimizations. Apply them before finalizing your request:
          </p>
          <div className="space-y-2 max-h-[30vh] overflow-y-auto pr-1">
            {items.map(item => {
              const isActioning = actioningId === item.id
              const isActioned = actionedIds.has(item.id)
              const isExpanded = expandedId === item.id
              
              return (
                <div
                  key={item.id}
                  className={`p-3.5 rounded-xl border transition-all space-y-2.5 ${
                    isActioned
                      ? 'border-emerald-500/20 bg-emerald-950/10 opacity-70'
                      : 'border-surface-border bg-surface'
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <span className="text-xs font-bold text-white font-mono">{item.current_resource}</span>
                        <span className="text-xs text-slate-400">→</span>
                        <span className="text-xs font-bold text-brand-400 font-mono">{item.suggested_resource}</span>
                      </div>
                      <p className="text-[11px] text-slate-400 leading-normal">{item.reason}</p>
                    </div>

                    <div className="text-right shrink-0">
                      <span className="text-[9px] text-slate-500 block uppercase font-semibold">Est. Saving</span>
                      <span className="text-xs font-bold text-emerald-400 font-mono">${(item.estimated_monthly_saving || 0).toFixed(2)}/mo</span>
                      <span className={`text-[8px] font-bold px-1.5 py-0.5 rounded uppercase font-mono block mt-1 ${
                        item.effort_level.toLowerCase() === 'low'
                          ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                          : 'bg-amber-500/10 text-amber-400 border border-amber-500/20'
                      }`}>
                        {item.effort_level} effort
                      </span>
                    </div>
                  </div>

                  {isExpanded && item.migration_steps && (
                    <div className="text-[11px] text-slate-400 bg-zinc-950/40 p-2.5 rounded-lg space-y-1.5 border border-zinc-900 font-mono">
                      <p className="font-bold text-white text-[8px] uppercase tracking-wider">Migration Steps:</p>
                      <ol className="list-decimal list-inside space-y-1 pl-0.5">
                        {item.migration_steps.map((step, idx) => (
                          <li key={idx} className="leading-relaxed">{step}</li>
                        ))}
                      </ol>
                    </div>
                  )}

                  <div className="flex items-center justify-between border-t border-zinc-800/40 pt-2.5 text-xs">
                    <button
                      type="button"
                      onClick={() => setExpandedId(isExpanded ? null : item.id)}
                      className="text-brand-400 hover:underline flex items-center gap-0.5 text-[10px]"
                    >
                      {isExpanded ? (
                        <>Hide Steps <ChevronUp size={11} /></>
                      ) : (
                        <>View Steps <ChevronDown size={11} /></>
                      )}
                    </button>

                    {!isActioned ? (
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => handleDismiss(item.id)}
                          className="px-2.5 py-1 rounded text-[10px] font-semibold text-slate-400 hover:text-white bg-zinc-850 hover:bg-zinc-800 transition-all"
                        >
                          Dismiss
                        </button>
                        <button
                          type="button"
                          onClick={() => handleApply(item.id)}
                          disabled={isActioning}
                          className="px-2.5 py-1 rounded text-[10px] font-bold bg-zinc-100 hover:bg-white text-zinc-900 flex items-center gap-1 transition-all shadow-md"
                        >
                          {isActioning ? (
                            <Loader2 className="animate-spin" size={10} />
                          ) : (
                            <Check size={10} />
                          )}
                          Apply
                        </button>
                      </div>
                    ) : (
                      <span className="text-[10px] text-emerald-400 font-bold flex items-center gap-1">
                        <Check size={12} /> Applied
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
          {items.length === 0 ? 'Continue' : 'Skip Migrations'}
        </button>
        <button
          type="button"
          onClick={onComplete}
          className="btn-primary text-xs py-1.5 px-3.5"
        >
          Finish & Submit
        </button>
      </div>
    </div>
  )
}
