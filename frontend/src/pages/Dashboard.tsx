import { Activity, AlertTriangle, ArrowRight, BadgeCheck, ClipboardList, MessageSquarePlus, Stethoscope, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import Disclaimer from '../components/Disclaimer'
import SystemStatus from '../components/SystemStatus'
import { Badge, Button, Card, CardHeader, EmptyState, RiskBadge, Spinner, Stat } from '../components/ui'
import { api } from '../lib/api'
import { DOCTOR_STATUS } from '../lib/access'
import { useAuth } from '../lib/auth'
import { relativeTime } from '../lib/format'
import type { Analytics, ConsultationSummary, History } from '../lib/types'

function greeting() {
  const h = new Date().getHours()
  return h < 12 ? 'good morning' : h < 17 ? 'good afternoon' : 'good evening'
}

/** Role-based home: patients, doctors (approved / awaiting approval) and administrators each get their own dashboard. */
export default function Dashboard() {
  const { user } = useAuth()
  if (user?.role === 'patient') return <PatientDashboard />
  if (user?.role === 'doctor') return user.doctor_status === 'approved' ? <StaffDashboard /> : <DoctorPendingDashboard />
  return <StaffDashboard admin />
}

/** Doctor whose credentials are not (yet) approved: application status only, no clinical data. */
function DoctorPendingDashboard() {
  const { user } = useAuth()
  const st = DOCTOR_STATUS[user?.doctor_status ?? 'not_submitted'] ?? DOCTOR_STATUS.not_submitted
  const action = user?.doctor_status === 'needs_info' ? 'respond to the request' : 'view my application'
  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
      <h1 className="text-[26px] font-medium text-slate-900">{greeting()}, {user?.full_name}</h1>
      <p className="mt-1 text-sm text-slate-500">doctor workspace</p>
      <Card className="mt-6">
        <div className="flex flex-col gap-4 p-6 sm:flex-row sm:items-start">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-amber-50 text-amber-700"><BadgeCheck className="h-5 w-5" /></div>
          <div className="flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-medium text-slate-900">credential review</h2>
              <Badge tone={st.tone}><span data-testid="dashboard-doctor-status">{st.label}</span></Badge>
            </div>
            <p className="mt-1 text-sm text-slate-600">{st.text}</p>
            <p className="mt-3 text-sm text-slate-600">
              Patient records, consultations and the review queue stay locked until an AIRA administrator approves your application.
              You will receive an email when the status changes.
            </p>
            <Link to="/application" className="mt-5 inline-flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700">
              {action} <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </Card>
    </div>
  )
}

function ApplicationsSummary() {
  const [counts, setCounts] = useState<Record<string, number> | null>(null)
  useEffect(() => { api.get<Record<string, number>>('/admin/doctor-applications/summary').then(setCounts).catch(() => setCounts({})) }, [])
  return (
    <Card className="h-fit">
      <CardHeader title="Doctor applications" subtitle="Credential reviews waiting for a decision" icon={<BadgeCheck className="h-5 w-5" />}
        action={<Link to="/admin/doctor-applications" className="text-sm font-medium text-brand-700 hover:underline">Review</Link>} />
      {!counts ? <Spinner /> : (
        <dl className="grid grid-cols-2 gap-3 px-6 pb-6 text-sm">
          {[['under review', counts.pending], ['info requested', counts.needs_info], ['approved', counts.approved], ['suspended / rejected', (counts.suspended ?? 0) + (counts.rejected ?? 0)]].map(([k, v]) => (
            <div key={k as string} className="rounded-xl bg-slate-50 px-3 py-2"><dt className="text-xs text-slate-500">{k}</dt><dd className="text-lg font-medium text-slate-900" data-testid={`apps-${k}`}>{v ?? 0}</dd></div>
          ))}
        </dl>
      )}
    </Card>
  )
}

function PatientDashboard() {
  const { user } = useAuth()
  const [consultations, setConsultations] = useState<ConsultationSummary[] | null>(null)
  const [history, setHistory] = useState<History | null>(null)
  const [stats, setStats] = useState<Analytics | null>(null)

  useEffect(() => {
    api.get<ConsultationSummary[]>('/consultations').then(setConsultations).catch(() => setConsultations([]))
    api.get<History>('/history').then(setHistory).catch(() => {})
    api.get<Analytics>('/analytics/me').then(setStats).catch(() => {})
  }, [])

  const active = consultations?.find((c) => c.status === 'active' && c.message_count > 0)
  const activeConditions = history?.conditions.filter((c) => c.status !== 'resolved' && !c.duplicate_of) ?? []
  const activeMeds = history?.medications.filter((m) => m.active && !m.duplicate_of) ?? []

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <div className="mb-10 flex flex-wrap items-end justify-between gap-6">
        <div>
          <h1 className="text-[28px] font-medium text-slate-900">{greeting()}, {user?.full_name.split(' ')[0]}</h1>
          <p className="mt-1 text-slate-500">how are you feeling today? describe it in your own words and aira will take it from there.</p>
        </div>
        <div className="flex gap-2">
          {active && <Link to={`/consult/${active.id}`}><Button variant="secondary">continue current</Button></Link>}
          <Link to="/consult/new"><Button>new consultation</Button></Link>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="h-fit lg:col-span-2">
          <CardHeader title="recent consultations" subtitle={stats ? `${stats.total_consultations} in total` : undefined} action={<Link to="/consultations" className="text-sm font-medium text-brand-700 hover:underline">View all</Link>} />
          {!consultations ? <Spinner /> : consultations.length === 0 ? (
            <EmptyState icon={<MessageSquarePlus className="h-6 w-6" />} title="No consultations yet" text="Start your first consultation, even something like “I have a cold” is fine."
              action={<Link to="/consult/new"><Button>Start consultation</Button></Link>} />
          ) : (
            <ul className="divide-y divide-slate-100 pb-2">
              {consultations.slice(0, 5).map((c) => (
                <li key={c.id}>
                  <Link to={c.status === 'active' ? `/consult/${c.id}` : `/consultations/${c.id}`} className="flex items-center gap-4 px-6 py-3.5 hover:bg-slate-50">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="truncate font-medium text-slate-900">{c.title}</span>
                        {c.status === 'active' && <Badge tone="brand">In progress</Badge>}
                      </div>
                      <div className="truncate text-sm text-slate-500">{c.summary || c.presenting_complaint || 'No messages yet'}</div>
                    </div>
                    <div className="flex shrink-0 flex-col items-end gap-1">
                      <RiskBadge level={c.risk_level} />
                      <span className="text-xs text-slate-400">{relativeTime(c.started_at)}</span>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Health snapshot" subtitle="What AIRA remembers" action={<Link to="/history" className="text-sm font-medium text-brand-700 hover:underline">Edit</Link>} />
            <div className="space-y-4 px-6 pb-5 pt-2 text-sm">
              <Snapshot label="Conditions" items={activeConditions.map((c) => c.name)} />
              <Snapshot label="Medications" items={activeMeds.map((m) => [m.name, m.dosage].filter(Boolean).join(' '))} />
              <Snapshot label="Allergies" items={history?.allergies.filter((a) => !a.duplicate_of).map((a) => a.substance) ?? []} tone="amber" />
            </div>
          </Card>
          <SystemStatus />
        </div>
      </div>
      <Disclaimer className="mt-6" />
    </div>
  )
}

function Snapshot({ label, items, tone = 'slate' }: { label: string; items: string[]; tone?: 'slate' | 'amber' }) {
  return (
    <div>
      <div className="mb-1.5 text-xs text-slate-500">{label}</div>
      {items.length ? (
        <div className="flex flex-wrap gap-1.5">{items.map((i) => <Badge key={i} tone={tone}>{i}</Badge>)}</div>
      ) : <div className="text-slate-400">None recorded</div>}
    </div>
  )
}

function StaffDashboard({ admin = false }: { admin?: boolean }) {
  const { user } = useAuth()
  const [stats, setStats] = useState<Analytics | null>(null)
  const [queue, setQueue] = useState<ConsultationSummary[] | null>(null)
  useEffect(() => {
    api.get<Analytics>('/analytics/system').then(setStats).catch(() => {})
    api.get<ConsultationSummary[]>('/doctor/review-queue').then(setQueue).catch(() => setQueue([]))
  }, [])
  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <h1 className="text-[26px] font-medium text-slate-900">{greeting()}, {user?.full_name}</h1>
      <p className="mt-1 text-sm text-slate-500">{admin ? 'administrator' : 'doctor'} workspace</p>
      <div className="my-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Patients" value={stats?.total_patients ?? '·'} icon={<Users className="h-5 w-5" />} />
        <Stat label="Consultations" value={stats?.total_consultations ?? '·'} icon={<ClipboardList className="h-5 w-5" />} tone="sky" />
        <Stat label="High-risk / emergency" value={stats?.high_risk_consultations ?? '·'} icon={<AlertTriangle className="h-5 w-5" />} tone="red" />
        <Stat label="Awaiting review" value={queue?.length ?? '·'} icon={<Stethoscope className="h-5 w-5" />} tone="amber" />
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="h-fit lg:col-span-2">
          <CardHeader title="Review queue" subtitle="Moderate / high / emergency consultations not yet reviewed" icon={<Activity className="h-5 w-5" />}
            action={<Link to="/doctor/review" className="text-sm font-medium text-brand-700 hover:underline">Open</Link>} />
          {!queue ? <Spinner /> : queue.length === 0 ? <EmptyState icon={<Stethoscope className="h-6 w-6" />} title="Nothing to review" /> : (
            <ul className="divide-y divide-slate-100 pb-2">
              {queue.slice(0, 6).map((c) => (
                <li key={c.id}>
                  <Link to={`/consultations/${c.id}`} className="flex items-center gap-4 px-6 py-3 hover:bg-slate-50">
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-medium text-slate-900">{c.title}</div>
                      <div className="truncate text-sm text-slate-500">{c.summary || c.presenting_complaint}</div>
                    </div>
                    <RiskBadge level={c.risk_level} />
                    <ArrowRight className="h-4 w-4 text-slate-400" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <div className="space-y-6">
          {admin && <ApplicationsSummary />}
          <SystemStatus />
        </div>
      </div>
    </div>
  )
}
