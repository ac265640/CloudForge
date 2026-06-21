import { useState } from 'react'
import { Sparkles, Loader2, AlertCircle } from 'lucide-react'
import { parseNaturalLanguage } from '../../services/api'
import toast from 'react-hot-toast'

interface Props {
  onParsed: (parsed: Record<string, unknown>) => void
}

export default function NaturalLanguageInput({ onParsed }: Props) {
  const [text, setText] = useState('')
  const [loading, setLoading] = useState(false)
  const [fallback, setFallback] = useState(false)

  const handleParse = async () => {
    if (text.trim().length < 10) {
      toast.error('Please describe what you need in more detail')
      return
    }
    setLoading(true)
    setFallback(false)
    try {
      const res = await parseNaturalLanguage(text)
      onParsed(res.data.parsed)
      if (res.data.fallback) {
        setFallback(true)
        toast.error('AI unavailable — form partially filled with defaults')
      } else {
        toast.success('Form filled from your description!')
      }
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to parse'
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="card border-brand-900/30 bg-surface-card mb-6">
      <div className="flex items-center gap-2 mb-3">
        <div className="w-7 h-7 rounded-lg bg-brand-600 flex items-center justify-center">
          <Sparkles size={14} className="text-white" />
        </div>
        <div>
          <p className="text-sm font-semibold text-white">Natural Language Input</p>
          <p className="text-xs text-slate-500">Describe what you need — AI fills the form</p>
        </div>
      </div>

      <textarea
        id="nl-input"
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder='e.g. "I need a Linux VM (Standard_B2s) and a storage account in Central India for a dev project called data-pipeline. Auto-destroy in 7 days."'
        className="input resize-none h-24 text-sm leading-relaxed"
        disabled={loading}
      />

      {fallback && (
        <div className="flex items-center gap-2 mt-2 text-xs text-yellow-400">
          <AlertCircle size={12} />
          AI unavailable — form partially filled with defaults. Please review.
        </div>
      )}

      <button
        id="nl-parse-btn"
        onClick={handleParse}
        disabled={loading || text.trim().length < 5}
        className="btn-primary mt-3 text-xs"
      >
        {loading ? (
          <><Loader2 size={13} className="animate-spin" /> Parsing with AI...</>
        ) : (
          <><Sparkles size={13} /> Fill Form with AI</>
        )}
      </button>
    </div>
  )
}
