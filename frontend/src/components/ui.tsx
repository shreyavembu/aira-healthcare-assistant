import clsx from 'clsx'
import { AlertCircle, Loader2 } from 'lucide-react'
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from 'react'
import { RISK } from '../lib/format'
import type { RiskLevel } from '../lib/types'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'

export function Button({ variant = 'primary', loading, className, children, disabled, ...props }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean }) {
  return (
    <button
      {...props}
      disabled={disabled || loading}
      className={clsx(
        'inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50',
        variant === 'primary' && 'bg-brand-700 text-white shadow-sm shadow-brand-900/10 hover:bg-brand-800',
        variant === 'secondary' && 'border border-brand-200 bg-white text-brand-800 hover:border-brand-300 hover:bg-brand-50',
        variant === 'ghost' && 'text-slate-600 hover:bg-brand-50 hover:text-brand-800',
        variant === 'danger' && 'bg-red-700 text-white hover:bg-red-800',
        className,
      )}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
      {children}
    </button>
  )
}

export function Card({ className, children, ...rest }: { className?: string; children: ReactNode } & React.HTMLAttributes<HTMLDivElement>) {
  return <div {...rest} className={clsx('rounded-2xl border border-slate-200/80 bg-white', className)}>{children}</div>
}

export function CardHeader({ title, subtitle, action, icon }: { title: ReactNode; subtitle?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3 px-6 pb-2 pt-5" data-icon={icon ? 'hidden' : undefined}>
      <div className="flex items-start gap-3">
        <div>
          <h2 className="text-[17px] font-semibold leading-snug text-slate-900">{title}</h2>
          {subtitle && <p className="mt-0.5 text-sm text-slate-500">{subtitle}</p>}
        </div>
      </div>
      {action}
    </div>
  )
}

export function Label({ children, htmlFor }: { children: ReactNode; htmlFor?: string }) {
  return <label htmlFor={htmlFor} className="mb-1.5 block text-sm font-medium text-slate-700">{children}</label>
}

const fieldCls = 'block w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/15'

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={clsx(fieldCls, className)} />
}

export function Select({ className, children, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={clsx(fieldCls, className)}>{children}</select>
}

export function Textarea({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={clsx(fieldCls, className)} />
}

export function Field({ label, id, children, hint }: { label: string; id?: string; children: ReactNode; hint?: string }) {
  return (
    <div>
      <Label htmlFor={id}>{label}</Label>
      {children}
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  )
}

export function RiskBadge({ level, className }: { level: RiskLevel; className?: string }) {
  const r = RISK[level] ?? RISK.unknown
  return (
    <span className={clsx('inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium', r.badge, className)}>
      <span className={clsx('h-1.5 w-1.5 rounded-full', level === 'emergency' ? 'bg-white' : r.dot)} aria-hidden />
      {r.label}
    </span>
  )
}

export function Badge({ children, tone = 'slate' }: { children: ReactNode; tone?: 'slate' | 'brand' | 'blue' | 'amber' | 'violet' }) {
  const tones = {
    slate: 'bg-slate-100 text-slate-700',
    brand: 'bg-brand-100 text-brand-800',
    blue: 'bg-sky-50 text-sky-700',
    amber: 'bg-amber-50 text-amber-700',
    violet: 'bg-violet-50 text-violet-700',
  }
  return <span className={clsx('inline-flex items-center rounded-full px-2.5 py-0.5 text-xs', tones[tone])}>{children}</span>
}

export function Spinner({ label = 'loading' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500" role="status">
      <Loader2 className="h-5 w-5 animate-spin text-brand-600" aria-hidden /> {label}
    </div>
  )
}

export function ErrorBox({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <div className="flex items-start gap-2 rounded-xl bg-red-50 px-3.5 py-2.5 text-sm text-red-800" role="alert">
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden /> <span>{message}</span>
    </div>
  )
}

export function EmptyState({ icon, title, text, action }: { icon: ReactNode; title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-14 text-center">
      <div className="mb-3 text-slate-400 [&_svg]:h-5 [&_svg]:w-5">{icon}</div>
      <h3 className="font-medium text-slate-800">{title}</h3>
      {text && <p className="mt-1 max-w-sm text-sm text-slate-500">{text}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function PageHeader({ title, subtitle, action }: { title: string; subtitle?: string; action?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-[28px] font-semibold leading-tight text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1.5 text-[15px] text-slate-500">{subtitle}</p>}
      </div>
      {action}
    </div>
  )
}

export function Stat({ label, value, icon, tone = 'brand' }: { label: string; value: ReactNode; icon: ReactNode; tone?: 'brand' | 'amber' | 'red' | 'sky' }) {
  const tones = { brand: 'bg-brand-50 text-brand-600', amber: 'bg-amber-50 text-amber-600', red: 'bg-red-50 text-red-600', sky: 'bg-sky-50 text-sky-600' }
  return (
    <Card className="p-5" data-tone={tones[tone] && tone}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="text-[28px] font-semibold leading-none text-brand-800">{value}</div>
          <div className="mt-2 text-sm text-slate-600">{label}</div>
        </div>
        <div className="text-brand-500 [&_svg]:h-[18px] [&_svg]:w-[18px]" aria-hidden>{icon}</div>
      </div>
    </Card>
  )
}
