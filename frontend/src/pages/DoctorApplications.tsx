import clsx from 'clsx'
import { ArrowRight, BadgeCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Card, EmptyState, ErrorBox, PageHeader, Spinner } from '../components/ui'
import { DOCTOR_STATUS } from '../lib/access'
import { api } from '../lib/api'
import { doctorName, formatDate } from '../lib/format'
import type { ApplicationRow } from '../lib/types'

const FILTERS = [
  { key: '', label: 'All' }, { key: 'pending', label: 'Under review' }, { key: 'needs_info', label: 'Information requested' },
  { key: 'approved', label: 'Approved' }, { key: 'rejected', label: 'Not approved' }, { key: 'suspended', label: 'Suspended' },
]

/** Admin: every doctor application, filterable by status (review queue first). */
export default function DoctorApplications() {
  const [filter, setFilter] = useState('pending')
  const [rows, setRows] = useState<ApplicationRow[] | null>(null)
  const [counts, setCounts] = useState<Record<string, number>>({})
  const [error, setError] = useState<string | null>(null)

  const choose = (key: string) => { if (key !== filter) { setRows(null); setFilter(key) } }

  useEffect(() => {
    api.get<ApplicationRow[]>(`/admin/doctor-applications${filter ? `?status=${filter}` : ''}`).then(setRows).catch((e) => setError(e.message))
    api.get<Record<string, number>>('/admin/doctor-applications/summary').then(setCounts).catch(() => {})
  }, [filter])

  const total = Object.values(counts).reduce((a, b) => a + b, 0)
  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <PageHeader title="Doctor Verification" subtitle="Review registration details and credential documents before granting clinical access" />
      <div className="mb-4 flex flex-wrap gap-2" role="tablist" aria-label="filter by status">
        {FILTERS.map((f) => (
          <button key={f.key} role="tab" aria-selected={filter === f.key} onClick={() => choose(f.key)}
            className={clsx('rounded-full px-3 py-1.5 text-sm', filter === f.key ? 'bg-slate-900 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-100')}>
            {f.label} <span className="opacity-70">{f.key ? counts[f.key] ?? 0 : total}</span>
          </button>
        ))}
      </div>
      <ErrorBox message={error} />
      <Card>
        {!rows ? <Spinner /> : rows.length === 0 ? (
          <EmptyState icon={<BadgeCheck className="h-6 w-6" />} title="No applications here" text="Applications appear when doctors register through AIRA for doctors." />
        ) : (
          <ul className="divide-y divide-slate-100">
            {rows.map((r) => {
              const st = DOCTOR_STATUS[r.status]
              return (
                <li key={r.id}>
                  <Link to={`/admin/doctor-applications/${r.id}`} className="flex items-center gap-4 px-6 py-4 hover:bg-slate-50">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-slate-900">{doctorName(r.full_name)}</span>
                        <Badge tone={st?.tone ?? 'slate'}>{st?.label ?? r.status}</Badge>
                        {!r.email_verified && <Badge tone="slate">Email not confirmed</Badge>}
                      </div>
                      <div className="mt-0.5 truncate text-sm text-slate-500">
                        {r.specialty} · reg. <span className="keep-case">{r.registration_number ?? '·'}</span> · {r.medical_council ?? '·'} · {r.document_count} document{r.document_count === 1 ? '' : 's'}
                      </div>
                    </div>
                    <div className="hidden text-right text-xs text-slate-500 sm:block">Submitted<br />{formatDate(r.submitted_at)}</div>
                    <ArrowRight className="h-4 w-4 text-slate-400" />
                  </Link>
                </li>
              )
            })}
          </ul>
        )}
      </Card>
    </div>
  )
}
