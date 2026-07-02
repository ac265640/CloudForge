import { useState, useEffect } from 'react'
import { getAssessmentQuestions, submitAssessment } from '../../services/api'
import { AlertTriangle, ArrowRight, Loader2, Sparkles } from 'lucide-react'

interface Question {
  id: string
  text: string
  type: string
  options: string[]
}

interface AssessmentResult {
  verdict: 'appropriate' | 'oversized' | 'undersized'
  recommended_sku: string | null
  current_sku: string
  cost_saving: number
  reasoning: string
  confidence: string
}

interface ProvisioningAssessmentProps {
  formData: any
  onComplete: (updatedSize?: string) => void
  onSkip: () => void
}

export default function ProvisioningAssessment({
  formData,
  onComplete,
  onSkip,
}: ProvisioningAssessmentProps) {
  const [questions, setQuestions] = useState<Question[]>([])
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState<AssessmentResult | null>(null)

  useEffect(() => {
    const fetchQuestions = async () => {
      try {
        const res = await getAssessmentQuestions({ form_data: formData })
        setQuestions(res.data.questions || [])
        // Set default values for answers
        const defaultAnswers: Record<string, string> = {}
        res.data.questions.forEach((q: Question) => {
          if (q.options && q.options.length > 0) {
            defaultAnswers[q.id] = q.options[0]
          }
        })
        setAnswers(defaultAnswers)
      } catch (err) {
        console.error('Failed to load assessment questions', err)
      } finally {
        setLoading(false)
      }
    }
    fetchQuestions()
  }, [formData])

  const handleSelectOption = (qId: string, option: string) => {
    setAnswers(prev => ({ ...prev, [qId]: option }))
  }

  const handleSubmit = async () => {
    setSubmitting(true)
    try {
      const res = await submitAssessment({
        form_data: formData,
        assessment_answers: answers,
      })
      setResult(res.data)
    } catch (err) {
      console.error('Assessment submission failed', err)
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-12 gap-3 text-slate-400">
        <Loader2 className="animate-spin text-brand-400" size={24} />
        <p className="text-xs">Analyzing resources sizing questions...</p>
      </div>
    )
  }

  if (result) {
    const isOversized = result.verdict === 'oversized'
    return (
      <div className="space-y-4 animate-fade-in">
        <div className={`p-4 rounded-xl border ${
          isOversized ? 'border-amber-500/30 bg-amber-500/10' : 'border-zinc-700 bg-zinc-800/40'
        }`}>
          <div className="flex items-start gap-3">
            {isOversized ? (
              <AlertTriangle className="text-amber-400 w-5 h-5 shrink-0 mt-0.5" />
            ) : (
              <Sparkles className="text-brand-300 w-5 h-5 shrink-0 mt-0.5" />
            )}
            <div className="space-y-1.5 flex-1">
              <h3 className="text-sm font-bold text-white">
                Sizing Verdict: {result.verdict.toUpperCase()}
              </h3>
              <p className="text-xs text-slate-300 leading-relaxed">
                {result.reasoning}
              </p>
            </div>
          </div>
        </div>

        {isOversized && result.recommended_sku && (
          <div className="p-3.5 bg-surface border border-surface-border rounded-xl flex items-center justify-between text-xs">
            <div>
              <span className="text-slate-500 font-semibold block">REDUCE SIZE</span>
              <span className="font-bold text-white">{result.current_sku}</span>
              <ArrowRight className="inline mx-2 text-slate-650" size={12} />
              <span className="font-bold text-emerald-400">{result.recommended_sku}</span>
            </div>
            <div className="text-right">
              <span className="text-slate-500 block font-semibold">MONTHLY SAVINGS</span>
              <span className="font-bold text-emerald-400">+${result.cost_saving.toFixed(2)}/mo</span>
            </div>
          </div>
        )}

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onSkip}
            className="btn-secondary text-xs py-1.5 px-3.5"
          >
            Keep Original Size
          </button>
          {isOversized && result.recommended_sku ? (
            <button
              type="button"
              onClick={() => onComplete(result.recommended_sku || undefined)}
              className="btn-primary text-xs py-1.5 px-3.5 bg-emerald-500 hover:bg-emerald-600 text-white border-0"
            >
              Accept Sizing Recommendation
            </button>
          ) : (
            <button
              type="button"
              onClick={() => onComplete()}
              className="btn-primary text-xs py-1.5 px-3.5"
            >
              Continue
            </button>
          )}
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-4 animate-fade-in">
      <div className="flex items-center gap-1.5">
        <Sparkles className="text-brand-300 w-4 h-4 shrink-0" />
        <h4 className="text-xs font-bold text-slate-300 uppercase tracking-wider">
          Provisioning Sizing Q&A
        </h4>
      </div>

      <div className="space-y-3.5">
        {questions.map((q, idx) => (
          <div key={q.id} className="space-y-1.5">
            <label className="text-xs font-semibold text-white block">
              {idx + 1}. {q.text}
            </label>
            <div className="flex flex-wrap gap-2">
              {q.options.map(opt => (
                <button
                  type="button"
                  key={opt}
                  onClick={() => handleSelectOption(q.id, opt)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all border ${
                    answers[q.id] === opt
                      ? 'border-brand-500/50 bg-brand-950/40 text-white'
                      : 'border-surface-border bg-surface text-slate-400 hover:text-white'
                  }`}
                >
                  {opt}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="flex justify-end gap-2 pt-4 border-t border-surface-border/50">
        <button
          type="button"
          onClick={onSkip}
          className="btn-secondary text-xs py-1.5 px-3.5"
        >
          Skip Sizing Check
        </button>
        <button
          type="button"
          onClick={handleSubmit}
          disabled={submitting}
          className="btn-primary text-xs py-1.5 px-3.5"
        >
          {submitting ? (
            <><Loader2 className="animate-spin" size={13} /> Analyzing...</>
          ) : (
            'Analyze Sizing'
          )}
        </button>
      </div>
    </div>
  )
}
