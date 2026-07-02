import { NavLink, useLocation } from 'react-router-dom'
import {
  LayoutDashboard,
  PlusCircle,
  Zap,
  Server,
  Activity,
  ScanSearch,
} from 'lucide-react'

const links = [
  { to: '/',                      label: 'Home',              icon: Zap },
  { to: '/dashboard',             label: 'Dashboard',         icon: LayoutDashboard },
  { to: '/new-request',           label: 'New Request',       icon: PlusCircle },
  { to: '/resource-group-analyzer', label: 'RG Analyzer',    icon: ScanSearch },
]

export default function Sidebar() {
  const location = useLocation()

  return (
    <aside className="fixed left-0 top-0 h-screen w-64 bg-surface-card border-r border-surface-border flex flex-col z-40">
      {/* Logo */}
      <div className="flex items-center gap-3 px-6 py-5 border-b border-surface-border">
        <div className="w-9 h-9 rounded-xl bg-brand-600 flex items-center justify-center shadow-md">
          <Server className="w-5 h-5 text-white" />
        </div>
        <div>
          <p className="text-sm font-bold text-white leading-none">InfraPlatform</p>
          <p className="text-xs text-slate-500 mt-0.5">Azure Self-Service</p>
        </div>
      </div>

      {/* Nav links */}
      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {links.map(({ to, label, icon: Icon }) => {
          const isActive =
            to === '/' ? location.pathname === '/' : location.pathname.startsWith(to)
          return (
            <NavLink
              key={to}
              to={to}
              className={isActive ? 'nav-link-active' : 'nav-link'}
            >
              <Icon className="w-4.5 h-4.5 shrink-0" size={18} />
              {label}
            </NavLink>
          )
        })}
      </nav>

      {/* Bottom status */}
      <div className="px-4 py-4 border-t border-surface-border">
        <div className="flex items-center gap-2.5 px-3 py-2 rounded-xl bg-surface">
          <Activity className="w-4 h-4 text-green-400" />
          <div>
            <p className="text-xs font-medium text-slate-300">API Status</p>
            <p className="text-xs text-green-400">Connected</p>
          </div>
        </div>
      </div>
    </aside>
  )
}

