import { Activity, AlertTriangle, ArrowRight, BadgeCheck, CalendarDays, ClipboardList, MessageSquarePlus, Stethoscope, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import Disclaimer from '../components/Disclaimer'
import SystemStatus from '../components/SystemStatus'
import { Badge, Button, Card, CardHeader, EmptyState, RiskBadge, Spinner, Stat } from '../components/ui'
import { api } from '../lib/api'
import { DOCTOR_STATUS } from '../lib/access'
import { useAuth } from '../lib/auth'
import { cap, displayName, doctorName, formatDay, formatTime, relativeTime } from '../lib/format'
import type { Analytics, Appointment, ConsultationSummary, History } from '../lib/types'
import { AppointmentStatus } from './Appointments'

function greeting() {
  const h = new Date().getHours()
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'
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
  const action = user?.doctor_status === 'needs_info' ? 'Respond to the Request' : 'View My Application'
  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
      <p className="text-sm font-semibold text-brand-700">Doctor Dashboard</p>
      <h1 className="mt-1 text-[30px] font-semibold leading-tight text-slate-900">{greeting()}, {displayName(user)}</h1>
      <Card className="mt-6">
        <div className="flex flex-col gap-4 p-6 sm:flex-row sm:items-start">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-amber-50 text-amber-700"><BadgeCheck className="h-5 w-5" /></div>
          <div className="flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold text-slate-900">Credential Review</h2>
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
      <CardHeader title="Doctor Verification" subtitle="Credential reviews waiting for a decision" icon={<BadgeCheck className="h-5 w-5" />}
        action={<Link to="/admin/doctor-applications" className="text-sm font-medium text-brand-700 hover:underline">Review</Link>} />
      {!counts ? <Spinner /> : (
        <dl className="grid grid-cols-2 gap-3 px-6 pb-6 text-sm">
          {[['Under review', counts.pending], ['Information requested', counts.needs_info], ['Approved', counts.approved], ['Suspended / rejected', (counts.suspended ?? 0) + (counts.rejected ?? 0)]].map(([k, v]) => (
            <div key={k as string} className="rounded-xl bg-brand-50 px-3 py-2"><dt className="text-xs text-slate-500">{k}</dt><dd className="text-lg font-semibold text-brand-800" data-testid={`apps-${k}`}>{v ?? 0}</dd></div>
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
  const [appointments, setAppointments] = useState<Appointment[] | null>(null)

  useEffect(() => {
    api.get<ConsultationSummary[]>('/consultations').then(setConsultations).catch(() => setConsultations([]))
    api.get<History>('/history').then(setHistory).catch(() => {})
    api.get<Analytics>('/analytics/me').then(setStats).catch(() => {})
    api.get<Appointment[]>('/appointments').then(setAppointments).catch(() => setAppointments([]))
  }, [])

  const active = consultations?.find((c) => c.status === 'active' && c.message_count > 0)
  const activeConditions = history?.conditions.filter((c) => c.status !== 'resolved' && !c.duplicate_of) ?? []
  const activeMeds = history?.medications.filter((m) => m.active && !m.duplicate_of) ?? []

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <div className="mb-10 flex flex-wrap items-end justify-between gap-6">
        <div>
          <p className="text-sm font-semibold text-brand-700">Patient Dashboard</p>
          <h1 className="mt-1 text-[30px] font-semibold leading-tight text-slate-900">{greeting()}, {user?.full_name.split(' ')[0]}</h1>
          <p className="mt-2 text-[15px] text-slate-500">How are you feeling today? Describe it in your own words and AIRA will take it from there.</p>
        </div>
        <div className="flex gap-2">
          {active && <Link to={`/consult/${active.id}`}><Button variant="secondary">Continue Current</Button></Link>}
          <Link to="/consult/new"><Button>New Consultation</Button></Link>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="h-fit min-w-0 lg:col-span-2">
          <CardHeader title="Recent Consultations" subtitle={stats ? `${stats.total_consultations} in total` : undefined} action={<Link to="/consultations" className="text-sm font-medium text-brand-700 hover:underline">View all</Link>} />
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
                        <span className="truncate font-medium text-slate-900">{cap(c.title)}</span>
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

        <div className="min-w-0 space-y-6">
          <PatientAppointments rows={appointments} />
          <Card>
            <CardHeader title="Health Snapshot" subtitle="What AIRA remembers" action={<Link to="/history" className="text-sm font-medium text-brand-700 hover:underline">Edit</Link>} />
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

/** Next appointments and the latest doctor's follow-up, so the patient sees the doctor's side of their care. */
function PatientAppointments({ rows }: { rows: Appointment[] | null }) {
  const upcoming = (rows ?? []).filter((a) => a.upcoming).sort((a, b) => a.starts_at.localeCompare(b.starts_at)).slice(0, 2)
  const followUp = (rows ?? []).filter((a) => a.status === 'completed' && (a.follow_up_instructions || a.follow_up_date))
    .sort((a, b) => b.starts_at.localeCompare(a.starts_at))[0]
  return (
    <Card>
      <CardHeader title="Appointments" action={<Link to="/appointments" className="text-sm font-medium text-brand-700 hover:underline">View all</Link>} />
      <div className="space-y-3 px-6 pb-5 pt-1 text-sm" data-testid="dashboard-appointments">
        {!rows ? <Spinner /> : upcoming.length === 0 ? <p className="text-slate-500">No upcoming appointments.</p> : upcoming.map((a) => (
          <div key={a.id}><div className="font-medium text-slate-900">{doctorName(a.doctor.full_name)}</div>
            <div className="text-brand-700">{formatDay(a.starts_at)}, {formatTime(a.starts_at)}</div></div>
        ))}
        {followUp && (
          <div className="rounded-xl bg-brand-50 px-3 py-2.5">
            <div className="text-xs font-semibold text-brand-800">Follow-up from {doctorName(followUp.doctor.full_name)}</div>
            {followUp.follow_up_instructions && <p className="mt-0.5 text-slate-800">{followUp.follow_up_instructions}</p>}
            {followUp.follow_up_date && <p className="mt-0.5 text-slate-600">Recommended by {formatDay(`${followUp.follow_up_date}T12:00:00`)}</p>}
          </div>
        )}
        <Link to="/appointments/book" className="inline-block font-medium text-brand-700 hover:underline">Book Appointment</Link>
      </div>
    </Card>
  )
}

function Snapshot({ label, items, tone = 'slate' }: { label: string; items: string[]; tone?: 'slate' | 'amber' }) {
  return (
    <div>
      <div className="mb-1.5 text-xs font-medium text-slate-500">{label}</div>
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
  const [appts, setAppts] = useState<Appointment[] | null>(null)
  useEffect(() => {
    api.get<Analytics>('/analytics/system').then(setStats).catch(() => {})
    api.get<ConsultationSummary[]>('/doctor/review-queue').then(setQueue).catch(() => setQueue([]))
    if (!admin) api.get<Appointment[]>('/doctor/appointments').then(setAppts).catch(() => setAppts([]))
  }, [admin])
  const upcoming = (appts ?? []).filter((a) => a.upcoming)
  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <p className="text-sm font-semibold text-brand-700">{admin ? 'Administrator Dashboard' : 'Doctor Dashboard'}</p>
      <h1 className="mt-1 text-[30px] font-semibold leading-tight text-slate-900">{greeting()}, {displayName(user)}</h1>
      <div className={`my-6 grid grid-cols-2 gap-4 ${admin ? 'lg:grid-cols-5' : 'lg:grid-cols-4'}`}>
        <Stat label="Patients" value={stats?.total_patients ?? '·'} icon={<Users className="h-5 w-5" />} />
        <Stat label="Consultations" value={stats?.total_consultations ?? '·'} icon={<ClipboardList className="h-5 w-5" />} tone="sky" />
        <Stat label="High-risk / emergency" value={stats?.high_risk_consultations ?? '·'} icon={<AlertTriangle className="h-5 w-5" />} tone="red" />
        <Stat label="Awaiting review" value={queue?.length ?? '·'} icon={<Stethoscope className="h-5 w-5" />} tone="amber" />
        {admin && <Stat label="Appointments" value={stats ? (stats.appointments?.booked ?? 0) + (stats.appointments?.completed ?? 0) : '·'} icon={<CalendarDays className="h-5 w-5" />} />}
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="min-w-0 space-y-6 lg:col-span-2">
        {!admin && (
          <Card>
            <CardHeader title="Upcoming Appointments" subtitle={appts ? `${upcoming.length} booked` : undefined}
              action={<Link to="/doctor/calendar" className="text-sm font-medium text-brand-700 hover:underline">My Calendar</Link>} />
            {!appts ? <Spinner /> : upcoming.length === 0 ? <p className="px-6 pb-5 text-sm text-slate-400">No upcoming appointments.</p> : (
              <ul className="divide-y divide-slate-100 pb-2" aria-label="dashboard appointments">
                {upcoming.slice(0, 5).map((a) => (
                  <li key={a.id}>
                    <Link to={`/doctor/appointments/${a.id}`} className="flex items-center gap-4 px-6 py-3 hover:bg-slate-50">
                      <div className="w-32 shrink-0 text-sm"><div className="font-medium text-slate-900">{formatDay(a.starts_at)}</div><div className="text-brand-700">{formatTime(a.starts_at)}</div></div>
                      <div className="min-w-0 flex-1"><div className="truncate font-medium text-slate-900">{a.patient?.full_name}</div>
                        <div className="truncate text-sm text-slate-500">{a.reason ?? 'No reason given'}</div></div>
                      <AppointmentStatus a={a} />
                      <ArrowRight className="h-4 w-4 text-slate-400" />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        )}
        <Card className="h-fit min-w-0">
          <CardHeader title="Review Queue" subtitle="Moderate / high / emergency consultations not yet reviewed" icon={<Activity className="h-5 w-5" />}
            action={<Link to="/doctor/review" className="text-sm font-medium text-brand-700 hover:underline">Open</Link>} />
          {!queue ? <Spinner /> : queue.length === 0 ? <EmptyState icon={<Stethoscope className="h-6 w-6" />} title="Nothing to review" /> : (
            <ul className="divide-y divide-slate-100 pb-2">
              {queue.slice(0, 6).map((c) => (
                <li key={c.id}>
                  <Link to={`/consultations/${c.id}`} className="flex items-center gap-4 px-6 py-3 hover:bg-slate-50">
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-medium text-slate-900">{cap(c.title)}</div>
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
        </div>
        <div className="min-w-0 space-y-6">
          {admin && <ApplicationsSummary />}
          <SystemStatus />
        </div>
      </div>
    </div>
  )
}
