import clsx from 'clsx'
import { LogOut, Menu, X } from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { hasClinicalAccess } from '../lib/access'
import { useAuth } from '../lib/auth'
import type { Role } from '../lib/types'
import Logo from './Logo'

/** clinical: for doctors, only shown once their credentials are approved (the backend enforces the same rule). */
interface NavItem { to: string; label: string; roles: Role[]; clinical?: boolean }

const NAV: NavItem[] = [
  { to: '/', label: 'home', roles: ['patient', 'doctor', 'admin'] },
  { to: '/consult/new', label: 'new consultation', roles: ['patient'] },
  { to: '/consultations', label: 'consultations', roles: ['patient'] },
  { to: '/history', label: 'health record', roles: ['patient'] },
  { to: '/reports', label: 'reports', roles: ['patient'] },
  { to: '/doctors', label: 'doctors', roles: ['patient', 'doctor', 'admin'], clinical: true },
  { to: '/doctor/patients', label: 'patients', roles: ['doctor', 'admin'], clinical: true },
  { to: '/doctor/review', label: 'review queue', roles: ['doctor', 'admin'], clinical: true },
  { to: '/application', label: 'my application', roles: ['doctor'] },
  { to: '/admin/doctor-applications', label: 'doctor applications', roles: ['admin'] },
  { to: '/admin', label: 'administration', roles: ['admin'] },
  { to: '/profile', label: 'profile', roles: ['patient'] },
]
const MORE: NavItem[] = [
  { to: '/knowledge', label: 'knowledge base', roles: ['patient', 'doctor', 'admin'], clinical: true },
  { to: '/analytics', label: 'analytics', roles: ['patient', 'doctor', 'admin'], clinical: true },
  { to: '/about', label: 'how aira works', roles: ['patient', 'doctor', 'admin'] },
]

export default function Layout() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  if (!user) return null
  const visible = (n: NavItem) => n.roles.includes(user.role) && (!n.clinical || user.role !== 'doctor' || hasClinicalAccess(user))
  const items = NAV.filter(visible)
  const more = MORE.filter(visible)
  const link = (n: NavItem) => (
    <li key={n.to}>
      <NavLink
        to={n.to}
        end={n.to === '/' || n.to === '/admin'}
        onClick={() => setOpen(false)}
        className={({ isActive }) => clsx(
          'block rounded-xl px-3 py-2 text-sm transition-colors',
          isActive ? 'bg-brand-50 font-medium text-brand-800' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900',
        )}
      >
        {n.label}
      </NavLink>
    </li>
  )

  const sidebar = (
    <nav className="flex h-full flex-col" aria-label="main">
      <div className="px-6 pb-6 pt-7"><Logo /></div>
      <div className="flex-1 overflow-y-auto px-3">
        <ul className="space-y-0.5">{items.map(link)}</ul>
        <ul className="mt-6 space-y-0.5 border-t border-slate-200/70 pt-4">{more.map(link)}</ul>
      </div>
      <div className="p-3">
        <div className="flex items-center gap-3 rounded-xl px-3 py-2">
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm text-slate-800">{user.full_name}</div>
            <div className="text-xs text-slate-500">{user.role === 'doctor' && user.doctor_status !== 'approved' ? 'doctor · awaiting approval' : user.role}</div>
          </div>
          <button onClick={logout} className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900" title="sign out" aria-label="sign out">
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </nav>
  )

  return (
    <div className="flex h-full">
      <aside className="hidden w-60 shrink-0 border-r border-slate-200/70 bg-slate-50 lg:block">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/30" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 bg-slate-50">
            <button className="absolute right-3 top-5 rounded-md p-1.5 text-slate-500 hover:bg-slate-100" onClick={() => setOpen(false)} aria-label="close menu">
              <X className="h-5 w-5" />
            </button>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-200/70 bg-slate-50 px-4 py-3 lg:hidden">
          <Logo />
          <button className="rounded-md p-2 text-slate-600 hover:bg-slate-100" onClick={() => setOpen(true)} aria-label="open menu">
            <Menu className="h-5 w-5" />
          </button>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
