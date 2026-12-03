import clsx from 'clsx'
import { CalendarDays } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Button, Card, EmptyState, ErrorBox, PageHeader, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { doctorName, formatLongDay, formatTime } from '../lib/format'
import type { Appointment } from '../lib/types'

type Tab = 'upcoming' | 'past' | 'cancelled'
const TABS: { key: Tab; label: string }[] = [{ key: 'upcoming', label: 'Upcoming' }, { key: 'past', label: 'Completed and Past' }, { key: 'cancelled', label: 'Cancelled' }]

export const tabOf = (a: Appointment): Tab => (a.status === 'cancelled' ? 'cancelled' : a.upcoming ? 'upcoming' : 'past')

export function AppointmentStatus({ a }: { a: Appointment }) {
  if (a.status === 'cancelled') return <Badge tone="slate">Cancelled{a.cancelled_by === 'doctor' ? ' by the doctor' : ''}</Badge>
  if (a.status === 'completed') return <Badge tone="brand">Completed</Badge>
  return a.upcoming ? <Badge tone="brand">Booked</Badge> : <Badge tone="slate">Awaiting doctor’s notes</Badge>
}

/** The doctor's assessment and follow-up instructions, as the patient sees them (written by the doctor, not by AIRA). */
export function DoctorNotes({ a }: { a: Appointment }) {
  if (!a.doctor_assessment && !a.follow_up_instructions && !a.follow_up_date) {
    return <p className="mt-2 text-sm text-slate-500">{doctorName(a.doctor.full_name)} did not add notes for this appointment.</p>
  }
  return (
    <div className="mt-3 rounded-xl bg-brand-50 px-4 py-3 text-sm" data-testid="doctor-notes">
      <div className="mb-2 text-xs font-semibold text-brand-800">Written by {doctorName(a.doctor.full_name)}</div>
      {a.doctor_assessment && <div className="mb-2"><div className="text-slate-500">Doctor's assessment</div><p className="text-slate-900">{a.doctor_assessment}</p></div>}
      {a.follow_up_instructions && <div className="mb-2"><div className="text-slate-500">Follow-up instructions</div><p className="whitespace-pre-line text-slate-900">{a.follow_up_instructions}</p></div>}
      {a.follow_up_date && (
        <div className="flex flex-wrap items-center gap-3">
          <span><span className="text-slate-500">Recommended follow-up: </span><span className="font-medium text-slate-900">{formatLongDay(`${a.follow_up_date}T12:00:00`)}</span></span>
          <Link to={`/appointments/book?doctor=${a.doctor.id}`} className="font-medium text-brand-700 hover:underline">Book Follow-up</Link>
        </div>
      )}
    </div>
  )
}

/** Patient: upcoming, past and cancelled appointments; upcoming ones can be cancelled. */
export default function Appointments() {
  const [rows, setRows] = useState<Appointment[] | null>(null)
  const [tab, setTab] = useState<Tab>('upcoming')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<number | null>(null)

  const load = () => api.get<Appointment[]>('/appointments').then(setRows).catch((e) => { setError(e.message); setRows([]) })
  useEffect(() => { load() }, [])

  const cancel = async (a: Appointment) => {
    const reason = prompt(`Cancel your appointment with ${doctorName(a.doctor.full_name)} on ${formatLongDay(a.starts_at)} at ${formatTime(a.starts_at)}?\n\nReason (optional):`)
    if (reason === null) return
    setBusy(a.id); setError(null)
    try { await api.post(`/appointments/${a.id}/cancel`, { reason }); await load() } catch (e) { setError((e as Error).message) } finally { setBusy(null) }
  }

  const list = (rows ?? []).filter((a) => tabOf(a) === tab)
  if (tab === 'upcoming') list.sort((a, b) => a.starts_at.localeCompare(b.starts_at))

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
      <PageHeader title="My Appointments" subtitle="Appointments you have booked with AIRA doctors."
        action={<Link to="/appointments/book"><Button>Book Appointment</Button></Link>} />
      <div className="mb-4 flex flex-wrap gap-2" role="tablist" aria-label="appointment status">
        {TABS.map((t) => {
          const n = (rows ?? []).filter((a) => tabOf(a) === t.key).length
          return (
            <button key={t.key} role="tab" aria-selected={tab === t.key} onClick={() => setTab(t.key)}
              className={clsx('rounded-xl px-3 py-1.5 text-sm transition-colors', tab === t.key ? 'bg-brand-100 font-medium text-brand-900' : 'text-slate-600 hover:bg-brand-50')}>
              {t.label} <span className="text-slate-400">{n}</span>
            </button>
          )
        })}
      </div>
      <ErrorBox message={error} />
      <Card className="mt-2">
        {!rows ? <Spinner /> : list.length === 0 ? (
          <EmptyState icon={<CalendarDays />} title={tab === 'upcoming' ? 'No upcoming appointments' : 'Nothing here yet'}
            text={tab === 'upcoming' ? 'After a consultation, AIRA may suggest a type of doctor. You can also book directly.' : undefined} />
        ) : (
          <ul className="divide-y divide-slate-100">
            {list.map((a) => (
              <li key={a.id} className="flex flex-col gap-3 px-6 py-4 sm:flex-row sm:items-start" data-testid="appointment">
                <div className="w-48 shrink-0">
                  <div className="text-sm font-semibold text-slate-900">{formatLongDay(a.starts_at).replace(/, \d{4}$/, '')}</div>
                  <div className="text-sm tabular-nums text-brand-700">{formatTime(a.starts_at)}–{formatTime(a.ends_at)}</div>
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-slate-900">{doctorName(a.doctor.full_name)}</span>
                    <AppointmentStatus a={a} />
                  </div>
                  <div className="text-sm text-slate-600">{[a.doctor.specialty, a.doctor.hospital, a.doctor.city].filter(Boolean).join(' · ')}</div>
                  {a.reason && <p className="mt-1 text-sm text-slate-600">Reason: {a.reason}</p>}
                  {a.consultation_id && <Link to={`/consultations/${a.consultation_id}`} className="mt-1 inline-block text-xs text-brand-700 hover:underline">From your consultation: {a.consultation_title}</Link>}
                  {a.status === 'cancelled' && a.cancel_reason && <p className="mt-1 text-xs text-slate-500">Cancellation reason: {a.cancel_reason}</p>}
                  {a.status === 'completed' && <DoctorNotes a={a} />}
                </div>
                {a.upcoming && (
                  <Button variant="ghost" className="self-start !px-3 !py-1.5 !text-red-700 hover:!bg-red-50 hover:!text-red-800" loading={busy === a.id} onClick={() => cancel(a)}>
                    Cancel
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
