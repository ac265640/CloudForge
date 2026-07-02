import { AlertCircle, ArrowRight, Check } from 'lucide-react'

interface Recommendation {
  recommended_resource: string
  display_name: string
  reason: string
  estimated_monthly_cost_current: number
  estimated_monthly_cost_suggested: number
  saving_percent: number
  show_card: boolean
}

interface RecommendationCardProps {
  recommendation: Recommendation
  onAccept: () => void
  onDecline: () => void
}

export default function RecommendationCard({
  recommendation,
  onAccept,
  onDecline,
}: RecommendationCardProps) {
  if (!recommendation.show_card) return null

  return (
    <div className="card border-brand-500/30 bg-brand-950/20 shadow-xl shadow-zinc-950/40 p-5 rounded-2xl animate-slide-up space-y-4">
      <div className="flex items-start gap-3.5">
        <div className="w-10 h-10 rounded-xl bg-brand-800/80 border border-brand-700/50 flex items-center justify-center shrink-0">
          <AlertCircle className="w-5 h-5 text-brand-300" />
        </div>
        <div className="space-y-1 flex-1">
          <h3 className="text-sm font-bold text-white flex items-center gap-1.5">
            💡 Smart Architecture Recommendation
          </h3>
          <p className="text-xs text-slate-400 leading-relaxed">
            {recommendation.reason}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-3 gap-3 p-3 bg-surface rounded-xl border border-surface-border text-center">
        <div>
          <p className="text-[10px] text-slate-500 uppercase font-semibold">Current (VM)</p>
          <p className="text-sm font-bold text-slate-300">${recommendation.estimated_monthly_cost_current}/mo</p>
        </div>
        <div className="flex items-center justify-center text-slate-600">
          <ArrowRight size={14} />
        </div>
        <div>
          <p className="text-[10px] text-brand-400 uppercase font-semibold">Suggested</p>
          <p className="text-sm font-bold text-white">${recommendation.estimated_monthly_cost_suggested}/mo</p>
        </div>
      </div>

      <div className="flex items-center justify-between gap-4 pt-2">
        <span className="text-[11px] font-semibold text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 px-2.5 py-1 rounded-full">
          Save {recommendation.saving_percent}% monthly cost
        </span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onDecline}
            className="px-3.5 py-1.5 rounded-lg text-xs font-semibold text-slate-400 hover:text-white bg-surface-hover hover:bg-surface-border transition-all"
          >
            Keep VM
          </button>
          <button
            type="button"
            onClick={onAccept}
            className="px-3.5 py-1.5 rounded-lg text-xs font-bold bg-zinc-100 hover:bg-white text-zinc-900 flex items-center gap-1 transition-all shadow-md"
          >
            <Check size={13} />
            Switch to {recommendation.display_name}
          </button>
        </div>
      </div>
    </div>
  )
}
