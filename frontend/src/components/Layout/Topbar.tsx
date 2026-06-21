import { Bell, User, LogOut } from 'lucide-react'
import { useAuth } from '../../context/AuthContext'

interface TopbarProps {
  title: string
  subtitle?: string
}

export default function Topbar({ title, subtitle }: TopbarProps) {
  const { user, logout, isAuthenticated } = useAuth()

  return (
    <header className="h-16 flex items-center justify-between px-8 border-b border-surface-border bg-surface-card/60 backdrop-blur-sm sticky top-0 z-30">
      <div>
        <h1 className="text-lg font-bold text-white leading-none">{title}</h1>
        {subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
      </div>
      <div className="flex items-center gap-3">
        <button className="btn-ghost w-9 h-9 p-0 flex items-center justify-center rounded-xl relative">
          <Bell size={18} />
          {/* Notification dot */}
          <span className="absolute top-1.5 right-1.5 w-2 h-2 bg-brand-500 rounded-full" />
        </button>

        {isAuthenticated && user ? (
          <div className="flex items-center gap-3">
            {/* User Profile Card */}
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-surface border border-surface-border">
              <div className="w-7 h-7 rounded-lg bg-brand-600 flex items-center justify-center shadow-md">
                <User size={14} className="text-white" />
              </div>
              <div className="text-left leading-none">
                <p className="text-xs font-bold text-white">{user.displayName}</p>
                <p className="text-[10px] text-slate-500 mt-0.5">{user.email}</p>
              </div>
              {user.role === 'admin' && (
                <span className="ml-1 text-[9px] font-extrabold uppercase px-1.5 py-0.5 rounded bg-brand-500/20 text-brand-300 border border-brand-500/30">
                  Admin
                </span>
              )}
            </div>

            {/* Logout Button */}
            <button
              onClick={logout}
              title="Sign Out"
              className="btn-ghost w-9 h-9 p-0 flex items-center justify-center rounded-xl border border-surface-border/50 text-slate-400 hover:text-rose-400 hover:bg-rose-950/20 hover:border-rose-900/30 transition-all duration-200"
            >
              <LogOut size={16} />
            </button>
          </div>
        ) : (
          <div className="flex items-center gap-2 px-3 py-2 rounded-xl bg-surface border border-surface-border">
            <div className="w-7 h-7 rounded-lg bg-slate-700 flex items-center justify-center">
              <User size={14} className="text-slate-400" />
            </div>
            <span className="text-xs text-slate-400 font-medium">Guest User</span>
          </div>
        )}
      </div>
    </header>
  )
}

