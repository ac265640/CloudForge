import { Link } from 'react-router-dom'
import Layout from '../components/Layout/Layout'
import { useAuth } from '../context/AuthContext'
import {
  Server,
  Shield,
  Clock,
  ArrowRight,
  CheckCircle2,
  Cpu,
  Database,
  Network,
  LogIn,
  RefreshCw,
  AlertTriangle,
  Globe,
} from 'lucide-react'

const features = [
  {
    icon: Globe,
    title: 'Natural Language Input',
    description: 'Describe what you need in plain English — AI fills the form for you automatically.',
    color: 'bg-zinc-800 border border-zinc-700',
  },
  {
    icon: Shield,
    title: 'Approval Workflows',
    description: 'Production deployments require approval via Microsoft Teams before resources are provisioned.',
    color: 'bg-zinc-800 border border-zinc-700',
  },
  {
    icon: Clock,
    title: 'Auto-Destroy Scheduling',
    description: 'Set an expiry date — resources are automatically decommissioned so you never waste credits.',
    color: 'bg-zinc-800 border border-zinc-700',
  },
]

const resources = [
  { icon: Cpu,      label: 'Virtual Machines',    desc: 'Windows & Linux, any SKU' },
  { icon: Database, label: 'Storage Accounts',    desc: 'LRS / GRS, hot & cool tiers' },
  { icon: Network,  label: 'Virtual Networks',    desc: 'Custom address spaces & subnets' },
  { icon: Server,   label: 'Resource Groups',     desc: 'Isolated environments per project' },
]

export default function Home() {
  const { isAuthenticated, loading, login, isMsalEnabled } = useAuth()

  return (
    <Layout title="Welcome" subtitle="Self-service Azure infrastructure">
      <div className="max-w-4xl mx-auto">
        {/* Hero */}
        <div className="text-center mb-16 animate-slide-up">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-zinc-800/60 border border-zinc-700 text-zinc-300 text-xs font-semibold mb-6">
            Console Overview
          </div>
          <h1 className="text-4xl font-extrabold leading-tight text-white mb-5 tracking-tight">
            Provision Azure Resources Without Writing Code
          </h1>
          <p className="text-base text-slate-400 max-w-2xl mx-auto leading-relaxed">
            Fill a form, describe your needs in English, and the platform generates Terraform,
            runs it, and shows you the results — no DevOps knowledge required.
          </p>

          <div className="flex flex-col items-center justify-center gap-4 mt-8">
            {loading ? (
              <button disabled className="btn bg-zinc-800 border border-zinc-750 text-slate-400 cursor-not-allowed justify-center py-2.5 px-6 rounded-xl">
                <RefreshCw size={16} className="animate-spin mr-2" />
                Signing in...
              </button>
            ) : isAuthenticated ? (
              <div className="flex items-center gap-4">
                <Link to="/new-request" className="btn bg-zinc-100 text-zinc-950 hover:bg-white active:bg-zinc-200 py-2.5 px-6 rounded-xl font-semibold shadow-sm transition-all">
                  Create New Request
                  <ArrowRight size={16} className="ml-1" />
                </Link>
                <Link to="/dashboard" className="btn bg-zinc-800 border border-zinc-700 text-white hover:bg-zinc-700 active:bg-zinc-900 py-2.5 px-6 rounded-xl font-semibold transition-all">
                  View Dashboard
                </Link>
              </div>
            ) : (
              <div className="flex flex-col items-center gap-4 w-full max-w-xs">
                <button onClick={login} className="w-full btn bg-zinc-100 text-zinc-950 hover:bg-white active:bg-zinc-200 justify-center py-3 rounded-xl font-semibold shadow-sm transition-all">
                  <LogIn size={16} className="mr-2" />
                  {isMsalEnabled ? 'Sign In with Microsoft' : 'Sign In'}
                </button>
                {!isMsalEnabled && (
                  <div className="flex items-start gap-2 px-4 py-3 rounded-xl bg-amber-500/5 border border-amber-500/10 text-[11px] text-amber-400/90 leading-relaxed font-medium">
                    <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                    <span>Development/Offline Mode — Mock Authentication Active</span>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Features */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5 mb-12">
          {features.map((f) => (
            <div key={f.title} className="card-hover">
              <div className={`w-10 h-10 rounded-xl ${f.color} flex items-center justify-center mb-4`}>
                <f.icon className="w-5 h-5 text-zinc-300" />
              </div>
              <h3 className="text-base font-semibold text-white mb-2">{f.title}</h3>
              <p className="text-xs text-slate-400 leading-relaxed">{f.description}</p>
            </div>
          ))}
        </div>

        {/* Supported Resources */}
        <div className="card mb-8">
          <h2 className="text-base font-semibold text-white mb-4">Supported Azure Resources</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {resources.map((r) => (
              <div key={r.label} className="flex flex-col items-start gap-2 p-3.5 rounded-xl bg-surface border border-surface-border hover:bg-surface-hover transition-colors duration-200">
                <r.icon size={18} className="text-zinc-400" />
                <div>
                  <p className="text-xs font-semibold text-white">{r.label}</p>
                  <p className="text-[11px] text-slate-500 mt-0.5">{r.desc}</p>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Budget banner */}
        <div className="flex items-start gap-3 px-5 py-4 rounded-xl bg-emerald-500/5 border border-emerald-500/10 text-xs text-slate-300">
          <CheckCircle2 size={16} className="text-emerald-400 shrink-0 mt-0.5" />
          <p className="leading-relaxed">
            <span className="font-semibold text-emerald-400">Budget Guardrails:</span>{' '}
            Platform infrastructure costs are budgeted within the subscription limits with automatic decommissioning safeguards.
          </p>
        </div>
      </div>
    </Layout>
  )
}
