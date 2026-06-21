import { useState, useEffect, ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import {
  ChevronRight, ChevronLeft, Check, Cpu, Database,
  Network, Link, Calendar, FileText, Loader2, Eye,
  AlertTriangle, Clock, CheckCircle2
} from 'lucide-react'
import NaturalLanguageInput from '../NaturalLanguageInput/NaturalLanguageInput'
import { createRequest } from '../../services/api'

// ── Constants ──────────────────────────────────────────────────────────────
const AZURE_REGIONS = [
  { value: 'centralindia',  label: 'Central India (Pune)' },
  { value: 'southindia',    label: 'South India (Chennai)' },
  { value: 'westindia',     label: 'West India (Mumbai)' },
  { value: 'eastus',        label: 'East US (Virginia)' },
  { value: 'westeurope',    label: 'West Europe (Netherlands)' },
  { value: 'southeastasia', label: 'Southeast Asia (Singapore)' },
]

const VM_SIZES = [
  { value: 'Standard_B1s',    label: 'B1s — 1 vCPU, 1 GB RAM (~$7/month)' },
  { value: 'Standard_B2s',    label: 'B2s — 2 vCPU, 4 GB RAM (~$30/month)' },
  { value: 'Standard_B4ms',   label: 'B4ms — 4 vCPU, 16 GB RAM (~$60/month)' },
  { value: 'Standard_D2s_v3', label: 'D2s v3 — 2 vCPU, 8 GB RAM (~$70/month)' },
]

const STEPS = ['Project', 'Resources', 'Schedule', 'Review']

// ── Form state type ─────────────────────────────────────────────────────────
interface FormState {
  project_name: string
  environment: string
  region: string
  resource_group_name: string
  // VM
  vm_enabled: boolean
  vm_os_type: string
  vm_size: string
  vm_admin_username: string
  // Storage
  storage_enabled: boolean
  storage_tier: string
  storage_replication: string
  // VNet
  vnet_enabled: boolean
  vnet_address_space: string
  vnet_subnet_name: string
  vnet_subnet_prefix: string
  // Private Endpoint
  pe_enabled: boolean
  // Schedule
  expiry_date: string
  notes: string
}

const DEFAULT_FORM: FormState = {
  project_name: '',
  environment: 'dev',
  region: 'centralindia',
  resource_group_name: '',
  vm_enabled: false,
  vm_os_type: 'Linux',
  vm_size: 'Standard_B2s',
  vm_admin_username: 'azureuser',
  storage_enabled: false,
  storage_tier: 'Standard',
  storage_replication: 'LRS',
  vnet_enabled: false,
  vnet_address_space: '10.0.0.0/16',
  vnet_subnet_name: 'default',
  vnet_subnet_prefix: '10.0.1.0/24',
  pe_enabled: false,
  expiry_date: '',
  notes: '',
}

// ── Helper: auto-suggest RG name ──────────────────────────────────────────
function suggestRGName(projectName: string, env: string): string {
  if (!projectName) return ''
  return `${projectName}-${env}-rg`
}

// ── Step indicator ──────────────────────────────────────────────────────────
function StepIndicator({ current, total, labels }: { current: number; total: number; labels: string[] }) {
  return (
    <div className="flex items-center gap-0 mb-8">
      {labels.map((label, i) => (
        <div key={label} className="flex items-center">
          <div className="flex flex-col items-center">
            <div
              className={`w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold transition-all duration-300 ${
                i < current
                  ? 'bg-zinc-800 text-white border border-zinc-700'
                  : i === current
                  ? 'bg-white text-zinc-950 ring-2 ring-zinc-500 ring-offset-2 ring-offset-surface'
                  : 'bg-surface-border text-slate-500'
              }`}
            >
              {i < current ? <Check size={14} /> : i + 1}
            </div>
            <span className={`text-xs mt-1 font-medium ${i === current ? 'text-white' : 'text-slate-500'}`}>
              {label}
            </span>
          </div>
          {i < total - 1 && (
            <div className={`h-px w-16 mx-1 mb-4 transition-all duration-300 ${i < current ? 'bg-zinc-700' : 'bg-surface-border'}`} />
          )}
        </div>
      ))}
    </div>
  )
}

// ── Toggle card ──────────────────────────────────────────────────────────────
function ToggleCard({
  icon: Icon,
  title,
  description,
  enabled,
  onToggle,
  color,
  children,
}: {
  icon: React.ComponentType<{ size?: number; className?: string }>
  title: string
  description: string
  enabled: boolean
  onToggle: () => void
  color: string
  children?: ReactNode
}) {
  return (
    <div className={`rounded-2xl border transition-all duration-300 ${
      enabled
        ? 'border-brand-600/50 bg-brand-950/40'
        : 'border-surface-border bg-surface-card hover:border-surface-border'
    }`}>
      <button
        type="button"
        onClick={onToggle}
        className="w-full flex items-center gap-4 p-4 text-left"
      >
        <div className={`w-10 h-10 rounded-xl ${color} flex items-center justify-center shrink-0`}>
          <Icon size={18} className="text-white" />
        </div>
        <div className="flex-1">
          <p className="text-sm font-semibold text-white">{title}</p>
          <p className="text-xs text-slate-500 mt-0.5">{description}</p>
        </div>
        <div className={`w-11 h-6 rounded-full transition-all duration-300 relative shrink-0 ${
          enabled ? 'bg-brand-600' : 'bg-surface-border'
        }`}>
          <div className={`absolute top-0.5 w-5 h-5 rounded-full bg-white shadow transition-all duration-300 ${
            enabled ? 'left-[22px]' : 'left-0.5'
          }`} />
        </div>
      </button>
      {enabled && children && (
        <div className="px-4 pb-4 pt-0 border-t border-surface-border/50 animate-fade-in">
          <div className="pt-4 space-y-3">{children}</div>
        </div>
      )}
    </div>
  )
}

// ── Main component ──────────────────────────────────────────────────────────
export default function RequestForm() {
  const navigate = useNavigate()
  const [step, setStep] = useState(0)
  const [form, setForm] = useState<FormState>(DEFAULT_FORM)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState<Record<string, unknown> | null>(null)

  const set = (field: keyof FormState, value: unknown) =>
    setForm((f) => ({ ...f, [field]: value }))

  // Auto-suggest RG name when project name or env changes
  useEffect(() => {
    if (form.project_name && !form.resource_group_name) {
      set('resource_group_name', suggestRGName(form.project_name, form.environment))
    }
  }, [form.project_name, form.environment])

  // ── AI fill ─────────────────────────────────────────────────────────────
  const handleAIParsed = (parsed: Record<string, unknown>) => {
    const vm = (parsed.virtual_machine as Record<string, unknown>) || {}
    const storage = (parsed.storage_account as Record<string, unknown>) || {}
    const vnet = (parsed.virtual_network as Record<string, unknown>) || {}
    const pe = (parsed.private_endpoint as Record<string, unknown>) || {}

    setForm((f) => {
      let expiryDateStr = f.expiry_date
      const expiryDays = parsed.expiry_days
      if (typeof expiryDays === 'number' && expiryDays > 0) {
        const date = new Date()
        date.setDate(date.getDate() + expiryDays)
        expiryDateStr = date.toISOString().split('T')[0] // Format as YYYY-MM-DD
      }

      return {
        ...f,
        project_name: (parsed.project_name as string) || f.project_name,
        environment: (parsed.environment as string) || f.environment,
        region: (parsed.region as string) || f.region,
        resource_group_name: (parsed.resource_group_name as string) || f.resource_group_name,
        // VM
        vm_enabled: !!vm.enabled,
        vm_os_type: (vm.os_type as string) || f.vm_os_type,
        vm_size: (vm.size as string) || f.vm_size,
        vm_admin_username: (vm.admin_username as string) || f.vm_admin_username,
        // Storage
        storage_enabled: !!storage.enabled,
        storage_tier: (storage.account_tier as string) || f.storage_tier,
        storage_replication: (storage.replication_type as string) || f.storage_replication,
        // VNet
        vnet_enabled: !!vnet.enabled,
        vnet_address_space: (vnet.address_space as string) || f.vnet_address_space,
        vnet_subnet_name: (vnet.subnet_name as string) || f.vnet_subnet_name,
        vnet_subnet_prefix: (vnet.subnet_prefix as string) || f.vnet_subnet_prefix,
        // PE
        pe_enabled: !!pe.enabled,
        // Expiry & Notes
        expiry_date: expiryDateStr,
        notes: (parsed.notes as string) || f.notes,
      }
    })
  }

  // ── Validation ───────────────────────────────────────────────────────────
  const validateStep = (): boolean => {
    if (step === 0) {
      if (!form.project_name || !/^[a-z0-9-]+$/.test(form.project_name)) {
        toast.error('Project name: lowercase letters, numbers and hyphens only')
        return false
      }
      if (!form.resource_group_name) {
        toast.error('Resource group name is required')
        return false
      }
    }
    return true
  }

  const nextStep = () => {
    if (validateStep()) setStep((s) => Math.min(s + 1, STEPS.length - 1))
  }

  // ── Submit ───────────────────────────────────────────────────────────────
  const handleSubmit = async () => {
    setSubmitting(true)
    try {
      const payload = {
        project_name: form.project_name,
        environment: form.environment,
        region: form.region,
        resource_group_name: form.resource_group_name,
        virtual_machine_config: form.vm_enabled
          ? { os_type: form.vm_os_type, size: form.vm_size, admin_username: form.vm_admin_username }
          : null,
        storage_account_config: form.storage_enabled
          ? { account_tier: form.storage_tier, replication_type: form.storage_replication }
          : null,
        virtual_network_config: form.vnet_enabled
          ? {
              address_space: form.vnet_address_space,
              subnet_name: form.vnet_subnet_name,
              subnet_prefix: form.vnet_subnet_prefix,
            }
          : null,
        private_endpoint_config: form.pe_enabled
          ? { target_resource: 'storage', subresource_names: ['blob'] }
          : null,
        expiry_date: form.expiry_date || null,
        notes: form.notes || null,
      }

      const res = await createRequest(payload)
      setResult(res.data)
      toast.success('Request submitted successfully!')
      setTimeout(() => navigate('/dashboard'), 2000)
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Submission failed'
      toast.error(message)
    } finally {
      setSubmitting(false)
    }
  }

  // ── Estimated cost ───────────────────────────────────────────────────────
  const estimatedDailyCost = (): number => {
    let cost = 0
    if (form.vm_enabled) {
      const vmCosts: Record<string, number> = {
        Standard_B1s: 7.3 / 30, Standard_B2s: 29.5 / 30,
        Standard_B4ms: 59.76 / 30, Standard_D2s_v3: 69.12 / 30,
      }
      cost += vmCosts[form.vm_size] || 1
    }
    if (form.storage_enabled) cost += 1 / 30
    if (form.pe_enabled) cost += 7.3 / 30
    return Math.round(cost * 100) / 100
  }

  // ── Render steps ─────────────────────────────────────────────────────────
  return (
    <>
      <NaturalLanguageInput onParsed={handleAIParsed} />

      <StepIndicator current={step} total={STEPS.length} labels={STEPS} />

      {/* Step 0 — Project Details */}
      {step === 0 && (
        <div className="space-y-4 animate-slide-up">
          <div className="card">
            <h2 className="text-base font-semibold text-white mb-4">Project Details</h2>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="label" htmlFor="project-name">Project Name *</label>
                <input
                  id="project-name"
                  className="input"
                  placeholder="my-project"
                  value={form.project_name}
                  onChange={(e) => set('project_name', e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, '-'))}
                />
                <p className="text-xs text-slate-600 mt-1">Lowercase, hyphens only</p>
              </div>
              <div>
                <label className="label" htmlFor="environment">Environment *</label>
                <select
                  id="environment"
                  className="select"
                  value={form.environment}
                  onChange={(e) => set('environment', e.target.value)}
                >
                  <option value="dev">Development</option>
                  <option value="staging">Staging</option>
                  <option value="prod">Production (requires approval)</option>
                </select>
              </div>
              <div>
                <label className="label" htmlFor="region">Azure Region *</label>
                <select
                  id="region"
                  className="select"
                  value={form.region}
                  onChange={(e) => set('region', e.target.value)}
                >
                  {AZURE_REGIONS.map((r) => (
                    <option key={r.value} value={r.value}>{r.label}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="rg-name">Resource Group Name *</label>
                <input
                  id="rg-name"
                  className="input"
                  placeholder="my-project-dev-rg"
                  value={form.resource_group_name}
                  onChange={(e) => set('resource_group_name', e.target.value)}
                />
              </div>
            </div>

            {form.environment === 'prod' && (
              <div className="mt-4 flex items-start gap-2.5 px-4 py-3 rounded-xl bg-amber-500/10 border border-amber-500/20 text-sm text-amber-400">
                <AlertTriangle size={16} className="shrink-0 mt-0.5" />
                <span>Production deployments require approval before running. You'll get a Teams notification.</span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Step 1 — Resources */}
      {step === 1 && (
        <div className="space-y-3 animate-slide-up">
          <ToggleCard
            icon={Cpu} title="Virtual Machine" description="Windows or Linux compute"
            enabled={form.vm_enabled} onToggle={() => set('vm_enabled', !form.vm_enabled)}
            color="bg-blue-600"
          >
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label">OS Type</label>
                <select className="select" value={form.vm_os_type} onChange={(e) => set('vm_os_type', e.target.value)}>
                  <option value="Linux">Linux (Ubuntu 22.04)</option>
                  <option value="Windows">Windows Server 2022</option>
                </select>
              </div>
              <div>
                <label className="label">VM Size</label>
                <select className="select" value={form.vm_size} onChange={(e) => set('vm_size', e.target.value)}>
                  {VM_SIZES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
                </select>
              </div>
              <div>
                <label className="label">Admin Username</label>
                <input className="input" value={form.vm_admin_username}
                  onChange={(e) => set('vm_admin_username', e.target.value)} />
              </div>
            </div>
          </ToggleCard>

          <ToggleCard
            icon={Database} title="Storage Account" description="Azure Blob or File storage"
            enabled={form.storage_enabled} onToggle={() => set('storage_enabled', !form.storage_enabled)}
            color="bg-emerald-600"
          >
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label">Account Tier</label>
                <select className="select" value={form.storage_tier} onChange={(e) => set('storage_tier', e.target.value)}>
                  <option value="Standard">Standard</option>
                  <option value="Premium">Premium</option>
                </select>
              </div>
              <div>
                <label className="label">Replication</label>
                <select className="select" value={form.storage_replication} onChange={(e) => set('storage_replication', e.target.value)}>
                  <option value="LRS">LRS — Locally Redundant (~$1/mo)</option>
                  <option value="GRS">GRS — Geo Redundant (~$2/mo)</option>
                  <option value="ZRS">ZRS — Zone Redundant (~$1.5/mo)</option>
                </select>
              </div>
            </div>
          </ToggleCard>

          <ToggleCard
            icon={Network} title="Virtual Network" description="Isolated network with subnets"
            enabled={form.vnet_enabled} onToggle={() => set('vnet_enabled', !form.vnet_enabled)}
            color="bg-purple-600"
          >
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="label">Address Space</label>
                <input className="input" value={form.vnet_address_space}
                  onChange={(e) => set('vnet_address_space', e.target.value)} />
              </div>
              <div>
                <label className="label">Subnet Name</label>
                <input className="input" value={form.vnet_subnet_name}
                  onChange={(e) => set('vnet_subnet_name', e.target.value)} />
              </div>
              <div>
                <label className="label">Subnet Prefix</label>
                <input className="input" value={form.vnet_subnet_prefix}
                  onChange={(e) => set('vnet_subnet_prefix', e.target.value)} />
              </div>
            </div>
          </ToggleCard>

          <ToggleCard
            icon={Link} title="Private Endpoint" description="Connect storage via private IP"
            enabled={form.pe_enabled} onToggle={() => set('pe_enabled', !form.pe_enabled)}
            color="bg-amber-600"
          >
            {!form.vnet_enabled && (
              <p className="text-xs text-amber-400 flex items-center gap-1.5">
                <AlertTriangle size={12} className="shrink-0" />
                <span>Private Endpoint requires a Virtual Network. Enable VNet above.</span>
              </p>
            )}
            {form.vnet_enabled && (
              <p className="text-xs text-slate-400">Will create a private endpoint connecting your storage account via the VNet subnet.</p>
            )}
          </ToggleCard>
        </div>
      )}

      {/* Step 2 — Schedule */}
      {step === 2 && (
        <div className="space-y-4 animate-slide-up">
          <div className="card">
            <h2 className="text-base font-semibold text-white mb-4">Auto-Destroy & Notes</h2>
            <div className="space-y-4">
              <div>
                <label className="label" htmlFor="expiry-date">
                  <Calendar size={13} className="inline mr-1" />
                  Auto-Destroy Date (optional)
                </label>
                <input
                  id="expiry-date"
                  type="datetime-local"
                  className="input"
                  value={form.expiry_date}
                  onChange={(e) => set('expiry_date', e.target.value)}
                  min={new Date().toISOString().slice(0, 16)}
                />
                <p className="text-xs text-slate-500 mt-1">
                  Resources will be automatically destroyed on this date. Leave blank for manual decommission.
                </p>
              </div>
              <div>
                <label className="label" htmlFor="notes">
                  <FileText size={13} className="inline mr-1" />
                  Notes / Description
                </label>
                <textarea
                  id="notes"
                  className="input resize-none h-24"
                  placeholder="What is this deployment for? Any special requirements?"
                  value={form.notes}
                  onChange={(e) => set('notes', e.target.value)}
                />
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Step 3 — Review */}
      {step === 3 && (
        <div className="space-y-4 animate-slide-up">
          <div className="card">
            <h2 className="text-base font-semibold text-white mb-4 flex items-center gap-2">
              <Eye size={16} className="text-brand-400" /> Review & Submit
            </h2>

            <div className="grid grid-cols-2 gap-3 text-sm mb-4">
              {[
                ['Project', form.project_name],
                ['Environment', form.environment.toUpperCase()],
                ['Region', AZURE_REGIONS.find(r => r.value === form.region)?.label || form.region],
                ['Resource Group', form.resource_group_name],
              ].map(([k, v]) => (
                <div key={k} className="flex flex-col gap-0.5 p-3 rounded-xl bg-surface">
                  <span className="text-xs text-slate-500">{k}</span>
                  <span className="text-sm font-medium text-white">{v}</span>
                </div>
              ))}
            </div>

            <div className="mb-4">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">Resources to provision</p>
              <div className="flex flex-wrap gap-2">
                {!form.vm_enabled && !form.storage_enabled && !form.vnet_enabled && (
                  <span className="badge badge-failed">No resources selected</span>
                )}
                {form.vm_enabled && <span className="badge badge-running">VM — {form.vm_size}</span>}
                {form.storage_enabled && <span className="badge badge-running">Storage — {form.storage_replication}</span>}
                {form.vnet_enabled && <span className="badge badge-running">VNet</span>}
                {form.pe_enabled && <span className="badge badge-running">Private Endpoint</span>}
              </div>
            </div>

            <div className="flex items-center justify-between p-3 rounded-xl bg-surface border border-surface-border">
              <span className="text-sm text-slate-400">Estimated daily cost</span>
              <span className="text-sm font-bold text-white">${estimatedDailyCost().toFixed(4)}/day</span>
            </div>

            {form.expiry_date && (
              <div className="mt-3 text-xs text-slate-500 flex items-center gap-1.5">
                <Clock size={12} className="shrink-0 text-slate-500" />
                <span>Auto-destroys: {new Date(form.expiry_date).toLocaleDateString('en-IN', { dateStyle: 'full' })}</span>
              </div>
            )}
          </div>

          {result && (
            <div className="card border-green-500/30 bg-green-500/10">
              <p className="text-sm font-semibold text-green-400 mb-2 flex items-center gap-1.5">
                <CheckCircle2 size={16} className="shrink-0 text-green-400" />
                <span>Submitted successfully!</span>
              </p>
              <p className="text-xs text-slate-400 font-mono">Deployment ID: {String(result.deployment_id)}</p>
              {Boolean(result.github_pr_url) && (
                <a href={String(result.github_pr_url ?? '')} target="_blank" rel="noreferrer"
                   className="text-xs text-brand-400 underline mt-1 block">
                  View GitHub PR →
                </a>
              )}
              <p className="text-xs text-slate-500 mt-2">Redirecting to dashboard…</p>
            </div>
          )}
        </div>
      )}

      {/* Navigation */}
      <div className="flex items-center justify-between mt-6">
        <button
          id="prev-step-btn"
          onClick={() => setStep((s) => Math.max(s - 1, 0))}
          disabled={step === 0}
          className="btn-secondary"
        >
          <ChevronLeft size={16} /> Back
        </button>

        {step < STEPS.length - 1 ? (
          <button id="next-step-btn" onClick={nextStep} className="btn-primary">
            Next <ChevronRight size={16} />
          </button>
        ) : (
          <button
            id="submit-btn"
            onClick={handleSubmit}
            disabled={submitting || (!form.vm_enabled && !form.storage_enabled && !form.vnet_enabled)}
            className="btn-primary"
          >
            {submitting ? (
              <><Loader2 size={15} className="animate-spin" /> Submitting…</>
            ) : (
              <>Submit Request <Check size={15} /></>
            )}
          </button>
        )}
      </div>
    </>
  )
}
