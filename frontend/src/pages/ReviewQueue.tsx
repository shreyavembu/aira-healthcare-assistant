import { Stethoscope } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Card, EmptyState, PageHeader, RiskBadge, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { cap, formatDate } from '../lib/format'
import type { ConsultationSummary } from '../lib/types'

export default function ReviewQueue() {
  const [items, setItems] = useState<ConsultationSummary[] | null>(null)
  useEffect(() => { api.get<ConsultationSummary[]>('/doctor/review-queue').then(setItems).catch(() => setItems([])) }, [])
  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <PageHeader title="Review Queue" subtitle="Consultations AIRA rated moderate, high or emergency risk that no doctor has reviewed yet." />
      <Card>
        {!items ? <Spinner /> : items.length === 0 ? <EmptyState icon={<Stethoscope className="h-6 w-6" />} title="All caught up" text="No consultations are waiting for review." /> : (
          <ul className="divide-y divide-slate-100">
            {items.map((c) => (
              <li key={c.id}>
                <Link to={`/consultations/${c.id}`} className="flex items-center gap-4 px-6 pb-5 pt-2 hover:bg-slate-50">
                  <span className="w-28 shrink-0 text-sm text-slate-500">{formatDate(c.started_at, true)}</span>
                  <div className="min-w-0 flex-1"><div className="font-medium text-slate-900">{cap(c.title)}</div><p className="line-clamp-2 text-sm text-slate-500">{c.summary ?? c.presenting_complaint}</p></div>
                  <RiskBadge level={c.risk_level} />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
