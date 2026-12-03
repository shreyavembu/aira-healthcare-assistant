import { ClipboardList, MessageSquarePlus, Search } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Button, Card, EmptyState, Input, PageHeader, RiskBadge, Select, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { cap, formatDate, relativeTime } from '../lib/format'
import type { ConsultationSummary } from '../lib/types'

export default function Consultations() {
  const [items, setItems] = useState<ConsultationSummary[] | null>(null)
  const [q, setQ] = useState('')
  const [risk, setRisk] = useState('all')

  useEffect(() => { api.get<ConsultationSummary[]>('/consultations').then(setItems).catch(() => setItems([])) }, [])

  const filtered = useMemo(() => (items ?? []).filter((c) => {
    const text = `${c.title} ${c.summary ?? ''} ${c.presenting_complaint ?? ''}`.toLowerCase()
    return (!q || text.includes(q.toLowerCase())) && (risk === 'all' || c.risk_level === risk) && c.message_count > 0
  }), [items, q, risk])

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <PageHeader title="Consultation History" subtitle="Most recent first. Open one to read it again or continue it."
        action={<Link to="/consult/new"><Button><MessageSquarePlus className="h-4 w-4" /> New consultation</Button></Link>} />
      <div className="mb-4 flex flex-wrap gap-3">
        <div className="relative min-w-60 flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search consultations…" className="pl-9" aria-label="Search" />
        </div>
        <Select value={risk} onChange={(e) => setRisk(e.target.value)} className="!w-48" aria-label="Filter by risk">
          <option value="all">All risk levels</option>
          <option value="low">Low</option><option value="moderate">Moderate</option><option value="high">High</option><option value="emergency">Emergency</option><option value="unknown">Not assessed</option>
        </Select>
      </div>
      <Card>
        {!items ? <Spinner /> : filtered.length === 0 ? (
          <EmptyState icon={<ClipboardList className="h-6 w-6" />} title={items.length ? 'No matching consultations' : 'No consultations yet'}
            action={!items.length && <Link to="/consult/new"><Button>Start a consultation</Button></Link>} />
        ) : (
          <ul className="divide-y divide-slate-100">
            {filtered.map((c) => (
              <li key={c.id}>
                <Link to={`/consult/${c.id}`} className="flex flex-wrap items-center gap-4 px-6 pb-5 pt-2 hover:bg-slate-50">
                  <div className="w-28 shrink-0 text-sm text-slate-500">
                    <div>{formatDate(c.started_at)}</div>
                    {c.last_message_at && <div className="text-xs text-slate-400">Last: {relativeTime(c.last_message_at)}</div>}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-slate-900">{cap(c.title)}</span>
                      {c.status === 'active' && <Badge tone="brand">In progress</Badge>}
                      {c.reviewed_at && <Badge tone="violet">Doctor reviewed</Badge>}
                    </div>
                    <p className="mt-0.5 line-clamp-2 text-sm text-slate-500">{c.summary || c.presenting_complaint}</p>
                    {c.last_message_preview && <p className="mt-0.5 truncate text-xs text-slate-400">Last message: {c.last_message_preview}</p>}
                  </div>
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
