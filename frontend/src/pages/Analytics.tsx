import { AlertTriangle, BarChart3, CheckCircle2, ClipboardList, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Card, CardHeader, EmptyState, PageHeader, Spinner, Stat } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { RISK, cap } from '../lib/format'
import type { Analytics as A } from '../lib/types'

const RISK_COLORS: Record<string, string> = { low: '#677f62', moderate: '#c9963b', high: '#c26a3d', emergency: '#b4232c', unknown: '#a8a094' }

export default function Analytics() {
  const { user } = useAuth()
  const [d, setD] = useState<A | null>(null)
  useEffect(() => { api.get<A>(user?.role === 'patient' ? '/analytics/me' : '/analytics/system').then(setD).catch(() => {}) }, [user])
  if (!d) return <Spinner />
  const isPatient = user?.role === 'patient'

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <PageHeader title="Analytics" subtitle={isPatient ? 'Trends across your consultations with AIRA.' : 'System-wide consultation trends (aggregated).'} />
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        {isPatient ? <Stat label="Completed" value={d.completed_consultations} icon={<CheckCircle2 className="h-5 w-5" />} /> : <Stat label="Patients" value={d.total_patients ?? 0} icon={<Users className="h-5 w-5" />} />}
        <Stat label="Consultations" value={d.total_consultations} icon={<ClipboardList className="h-5 w-5" />} tone="sky" />
        <Stat label="In progress" value={d.active_consultations} icon={<BarChart3 className="h-5 w-5" />} tone="amber" />
        <Stat label="High risk / emergency" value={d.high_risk_consultations} icon={<AlertTriangle className="h-5 w-5" />} tone="red" />
      </div>
      {d.total_consultations === 0 ? <Card><EmptyState icon={<BarChart3 className="h-6 w-6" />} title="No data yet" text="Analytics appear once consultations have been recorded." /></Card> : (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card className="lg:col-span-2">
            <CardHeader title="Consultations, Last 30 Days" />
            <div className="h-64 px-3 py-4">
              <ResponsiveContainer>
                <AreaChart data={d.daily.map((x) => ({ ...x, label: x.date.slice(5) }))}>
                  <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#677f62" stopOpacity={0.35} /><stop offset="100%" stopColor="#677f62" stopOpacity={0} /></linearGradient></defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6e1d8" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#78726a' }} interval={4} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#78726a' }} width={28} />
                  <Tooltip />
                  <Area type="monotone" dataKey="count" name="Consultations" stroke="#52684d" strokeWidth={2} fill="url(#g)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card>
            <CardHeader title="Most Common Symptoms" />
            <div className="h-72 px-3 py-4">
              {d.top_symptoms.length ? (
                <ResponsiveContainer>
                  <BarChart data={d.top_symptoms} layout="vertical" margin={{ left: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e6e1d8" horizontal={false} />
                    <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: '#78726a' }} />
                    <YAxis type="category" dataKey="name" width={110} tickFormatter={(v: string) => cap(v)} tick={{ fontSize: 12, fill: '#46423c' }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Mentions" fill="#677f62" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : <p className="p-4 text-sm text-slate-400">No symptoms recorded yet.</p>}
            </div>
          </Card>
          <Card>
            <CardHeader title="Risk Distribution" />
            <div className="h-72 px-3 py-4">
              <ResponsiveContainer>
                <BarChart data={d.risk_distribution.map((r) => ({ ...r, label: RISK[r.level]?.label ?? r.level }))}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6e1d8" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#78726a' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#78726a' }} width={28} />
                  <Tooltip />
                  <Bar dataKey="count" name="Consultations" radius={[4, 4, 0, 0]}>
                    {d.risk_distribution.map((r) => <Cell key={r.level} fill={RISK_COLORS[r.level]} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </div>
      )}
    </div>
  )
}
