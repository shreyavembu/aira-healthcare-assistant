import type { ReactNode } from 'react'
import Logo from './Logo'

type Variant = 'patient' | 'doctor' | 'admin'

const PANEL: Record<Variant, { kicker?: string; title: string; points: string[] }> = {
  patient: {
    title: 'a calm place to talk about your health.',
    points: [
      'describe how you feel, in text or voice, in your own language.',
      'aira asks careful follow-up questions and remembers your history.',
      'warning signs are flagged straight away, with clear urgent-care advice.',
    ],
  },
  doctor: {
    kicker: 'aira for doctors',
    title: 'review the cases your patients choose to share.',
    points: [
      'register with your medical council details and credential documents.',
      'an aira administrator reviews every application before clinical access is given.',
      'once approved, see consenting patients’ ai consultations, history and reports.',
    ],
  },
  admin: {
    kicker: 'aira administration',
    title: 'accounts, credentials and the audit trail.',
    points: [
      'review doctor applications and their documents.',
      'every decision is recorded and the doctor is notified.',
      'manage the knowledge base, directory and data retention.',
    ],
  },
}

export default function AuthShell({ children, variant = 'patient' }: { children: ReactNode; variant?: Variant }) {
  const p = PANEL[variant]
  return (
    <div className="flex min-h-full">
      <div className={`hidden w-[44%] flex-col px-14 py-12 lg:flex ${variant === 'patient' ? 'bg-brand-50' : 'bg-slate-100'}`}>
        <Logo size="lg" />
        <div className="my-auto max-w-sm">
          {p.kicker && <div className="mb-3 text-sm font-medium text-brand-700">{p.kicker}</div>}
          <h1 className="text-[34px] font-medium leading-tight text-slate-900">{p.title}</h1>
          <ul className="mt-8 space-y-4 text-slate-600">
            {p.points.map((pt) => <li key={pt} className="border-l-2 border-brand-300 pl-4">{pt}</li>)}
          </ul>
        </div>
        <p className="text-xs text-slate-500">academic prototype · not a medical device · does not replace a doctor</p>
      </div>
      <div className="flex flex-1 items-center justify-center px-4 py-10 sm:px-8">
        <div className="w-full max-w-sm">
          <div className="mb-10 lg:hidden"><Logo size="lg" /></div>
          {p.kicker && <div className="mb-2 text-sm font-medium text-brand-700 lg:hidden">{p.kicker}</div>}
          {children}
        </div>
      </div>
    </div>
  )
}
