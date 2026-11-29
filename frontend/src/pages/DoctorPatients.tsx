import { Search, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Card, EmptyState, ErrorBox, Input, PageHeader, RiskBadge, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { relativeTime } from '../lib/format'
import type { RiskLevel } from '../lib/types'

interface Row {
  id: number; full_name: string; email: string; age: number | null; gender: string | null; consultation_count: number
  last_consultation_at: string | null; last_risk_level: RiskLevel | null; active_conditions: string[]
}

export default function DoctorPatients() {
  const { user } = useAuth()
  const [rows, setRows] = useState<Row[] | null>(null)
  const [q, setQ] = useState('')
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { api.get<Row[]>('/doctor/patients').then(setRows).catch((e) => setError(e.message)) }, [])
  const filtered = (rows ?? []).filter((r) => `${r.full_name} ${r.email} ${r.active_conditions.join(' ')}`.toLowerCase().includes(q.toLowerCase()))

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <PageHeader title="Patients" subtitle={user?.role === 'doctor' ? 'Patients who have consented to share their records with doctors.' : 'All patients (admin view).'} />
      <ErrorBox message={error} />
      <div className="relative mb-4 mt-2 max-w-md">
        <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name, email or condition" className="pl-9" aria-label="Search patients" />
      </div>
      <Card>
        {!rows ? <Spinner /> : filtered.length === 0 ? <EmptyState icon={<Users className="h-6 w-6" />} title="No patients" /> : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-100 text-xs text-slate-500">
                <tr><th className="px-6 py-3">Patient</th><th>Age / gender</th><th>Conditions</th><th>Consultations</th><th>Last risk</th><th className="pr-5">Last seen</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="px-6 py-3"><Link to={`/doctor/patients/${r.id}`} className="font-medium text-brand-700 hover:underline">{r.full_name}</Link><div className="text-xs text-slate-500">{r.email}</div></td>
                    <td className="text-slate-600">{r.age ?? '·'} {r.gender ? `· ${r.gender}` : ''}</td>
                    <td><div className="flex flex-wrap gap-1">{r.active_conditions.slice(0, 3).map((c) => <Badge key={c} tone="violet">{c}</Badge>)}</div></td>
                    <td className="text-slate-600">{r.consultation_count}</td>
                    <td>{r.last_risk_level ? <RiskBadge level={r.last_risk_level} /> : '·'}</td>
                    <td className="pr-5 text-slate-500">{r.last_consultation_at ? relativeTime(r.last_consultation_at) : '·'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
