import clsx from 'clsx'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Button, Card, CardHeader, ErrorBox, Field, Input, PageHeader, Select, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { displayName, formatDay, formatLongDay, formatTime, localDay, localIso } from '../lib/format'
import type { Appointment, CalendarSlot, DoctorCalendar as Cal } from '../lib/types'

const DURATIONS = [15, 20, 30, 45, 60]

function mondayOf(d: Date) {
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate())
  x.setDate(x.getDate() - ((x.getDay() + 6) % 7))
  return x
}
const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n)

const SLOT_STYLE: Record<CalendarSlot['status'], string> = {
  open: 'border-brand-200 bg-white text-brand-800 hover:bg-brand-50',
  blocked: 'border-slate-200 bg-slate-100 text-slate-500 line-through decoration-slate-400 hover:bg-slate-200/70',
  booked: 'border-brand-700 bg-brand-700 text-white hover:bg-brand-800',
}

/** Approved doctor: a simple weekly calendar of declared times, bookings and blocked periods. */
export default function DoctorCalendar() {
  const { user } = useAuth()
  const [week, setWeek] = useState(() => mondayOf(new Date()))
  const [cal, setCal] = useState<Cal | null>(null)
  const [upcoming, setUpcoming] = useState<Appointment[] | null>(null)
  const [selected, setSelected] = useState<CalendarSlot | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const today = localDay(new Date())
  const [avail, setAvail] = useState({ date: today, start: '09:00', end: '12:00', duration: 30 })
  const [block, setBlock] = useState({ date: today, start: '13:00', end: '14:00' })

  const load = useCallback(() => {
    const from = week.toISOString(), to = addDays(week, 7).toISOString()
    api.get<Cal>(`/doctor/calendar?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`).then((c) => {
      setCal(c)
      setSelected((s) => (s ? c.slots.find((x) => x.id === s.id) ?? null : null))
    }).catch((e) => setError(e.message))
    api.get<Appointment[]>('/doctor/appointments').then((r) => setUpcoming(r.filter((a) => a.upcoming))).catch(() => setUpcoming([]))
  }, [week])
  useEffect(() => { load() }, [load])

  const days = useMemo(() => Array.from({ length: 7 }, (_, i) => addDays(week, i)), [week])
  const byDay = (d: Date) => (cal?.slots ?? []).filter((s) => localDay(s.starts_at) === localDay(d))
  const appt = selected?.appointment_id ? cal?.appointments.find((a) => a.id === selected.appointment_id) : undefined

  const run = async (key: string, fn: () => Promise<string | void>) => {
    setBusy(key); setError(null); setNotice(null)
    try { const msg = await fn(); if (msg) setNotice(msg); load() } catch (e) { setError((e as Error).message) } finally { setBusy(null) }
  }
  const addAvailability = (e: React.FormEvent) => {
    e.preventDefault()
    run('avail', async () => {
      const r = await api.post<{ created: number; skipped: number }>('/doctor/availability', {
        start: localIso(avail.date, avail.start), end: localIso(avail.date, avail.end), duration_minutes: avail.duration })
      setWeek(mondayOf(new Date(`${avail.date}T12:00:00`)))
      return `${r.created} time slot${r.created === 1 ? '' : 's'} added${r.skipped ? `; ${r.skipped} skipped because they overlap existing times or have passed` : ''}.`
    })
  }
  const blockTime = (e: React.FormEvent) => {
    e.preventDefault()
    run('block', async () => {
      const r = await api.post<{ blocked: number; booked_in_period: boolean }>('/doctor/availability/block', {
        start: localIso(block.date, block.start), end: localIso(block.date, block.end) })
      setWeek(mondayOf(new Date(`${block.date}T12:00:00`)))
      return `${r.blocked} free slot${r.blocked === 1 ? '' : 's'} blocked.${r.booked_in_period ? ' A booked appointment in this period was kept; cancel it separately if needed.' : ''}`
    })
  }
  const setStatus = (s: CalendarSlot, status: 'open' | 'blocked') => run(`slot-${s.id}`, async () => { await api.patch(`/doctor/slots/${s.id}`, { status }) })
  const remove = (s: CalendarSlot) => run(`slot-${s.id}`, async () => { await api.del(`/doctor/slots/${s.id}`); setSelected(null) })
  const cancel = (a: Appointment) => {
    const reason = prompt(`Cancel the appointment with ${a.patient?.full_name} on ${formatLongDay(a.starts_at)} at ${formatTime(a.starts_at)}?\nThe patient is notified.\n\nReason (shown to the patient):`)
    if (reason === null) return
    run(`appt-${a.id}`, async () => { await api.post(`/doctor/appointments/${a.id}/cancel`, { reason }); return 'Appointment cancelled. The time is now blocked; reopen it if you are available.' })
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <PageHeader title="My Calendar" subtitle={`Availability and appointments for ${displayName(user)}`} />
      <div className="grid gap-6 lg:grid-cols-3 [&>*]:min-w-0">
        <div className="space-y-6 lg:col-span-2">
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-3 px-6 pb-3 pt-5">
              <h2 className="text-[17px] font-semibold text-slate-900">Week of {formatLongDay(week).replace(/^\w+, /, '')}</h2>
              <div className="flex items-center gap-1">
                <Button variant="ghost" className="!px-2" aria-label="previous week" onClick={() => setWeek(addDays(week, -7))}><ChevronLeft className="h-4 w-4" /></Button>
                <Button variant="secondary" className="!px-3 !py-1.5" onClick={() => setWeek(mondayOf(new Date()))}>This Week</Button>
                <Button variant="ghost" className="!px-2" aria-label="next week" onClick={() => setWeek(addDays(week, 7))}><ChevronRight className="h-4 w-4" /></Button>
              </div>
            </div>
            {!cal ? <Spinner /> : (
              <div className="grid grid-cols-1 gap-px border-t border-slate-100 bg-slate-100 sm:grid-cols-7" aria-label="week">
                {days.map((d) => {
                  const slots = byDay(d)
                  const isToday = localDay(d) === today
                  return (
                    <div key={d.toISOString()} className="min-w-0 bg-white px-2 pb-3 pt-2">
                      <div className={clsx('mb-2 rounded-lg px-1.5 py-1 text-xs', isToday ? 'bg-brand-100 font-semibold text-brand-900' : 'font-medium text-slate-600')}>
                        {formatDay(d)}
                      </div>
                      <div className="flex flex-wrap gap-1 sm:flex-col">
                        {slots.map((s) => (
                          <button key={s.id} type="button" onClick={() => setSelected(s)} title={s.patient_name ?? s.status}
                            className={clsx('rounded-lg border px-1.5 py-1 text-left text-xs tabular-nums transition-colors', SLOT_STYLE[s.status],
                              selected?.id === s.id && 'ring-2 ring-brand-500 ring-offset-1')}>
                            {formatTime(s.starts_at)}
                            {s.status === 'booked' && <span className="block truncate font-medium">{s.patient_name}</span>}
                          </button>
                        ))}
                        {slots.length === 0 && <span className="px-1.5 text-xs text-slate-300">No times</span>}
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
            <div className="flex flex-wrap gap-4 border-t border-slate-100 px-6 py-3 text-xs text-slate-500">
              <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded border border-brand-200 bg-white" /> Free</span>
              <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded bg-brand-700" /> Booked</span>
              <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded bg-slate-200" /> Blocked</span>
            </div>
          </Card>

          <Card>
            <CardHeader title="Upcoming Appointments" subtitle="All future bookings, soonest first" />
            {!upcoming ? <Spinner /> : upcoming.length === 0 ? <p className="px-6 pb-5 text-sm text-slate-400">No upcoming appointments.</p> : (
              <ul className="divide-y divide-slate-100 pb-2" aria-label="upcoming appointments">
                {upcoming.map((a) => (
                  <li key={a.id} className="flex flex-wrap items-start gap-4 px-6 py-3">
                    <div className="w-36 shrink-0 text-sm"><div className="font-medium text-slate-900">{formatDay(a.starts_at)}</div>
                      <div className="tabular-nums text-brand-700">{formatTime(a.starts_at)}–{formatTime(a.ends_at)}</div></div>
                    <div className="min-w-0 flex-1 text-sm">
                      <Link to={`/doctor/appointments/${a.id}`} className="font-medium text-brand-700 hover:underline">{a.patient?.full_name}</Link>
                      <div className="text-slate-600">{a.reason ?? 'No reason given'}</div>
                      <div className="mt-0.5 text-xs text-slate-500">{a.share_records ? 'Patient shared their AIRA records for this appointment' : 'Records not shared'}</div>
                    </div>
                    <Button variant="ghost" className="!px-3 !py-1.5 !text-red-700 hover:!bg-red-50" loading={busy === `appt-${a.id}`} onClick={() => cancel(a)}>Cancel</Button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

        <div className="space-y-6">
          {notice && <p className="rounded-xl bg-brand-50 px-4 py-3 text-sm text-brand-900" role="status">{notice}</p>}
          <ErrorBox message={error} />

          {selected && (
            <Card>
              <CardHeader title={`${formatDay(selected.starts_at)}, ${formatTime(selected.starts_at)}–${formatTime(selected.ends_at)}`}
                subtitle={selected.status === 'booked' ? 'Booked' : selected.status === 'blocked' ? 'Blocked: not offered to patients' : 'Free: patients can book this time'} />
              <div className="space-y-3 px-6 pb-5 text-sm">
                {selected.status === 'booked' && appt && (
                  <>
                    <div><div className="text-slate-500">Patient</div><div className="font-medium text-slate-900">{appt.patient?.full_name}
                      {appt.patient?.age != null && <span className="font-normal text-slate-500"> · {appt.patient.age} years</span>}</div></div>
                    <div><div className="text-slate-500">Reason</div><div className="text-slate-800">{appt.reason ?? 'No reason given'}</div></div>
                    <div>{appt.share_records ? <Badge tone="brand">AIRA records shared</Badge> : <Badge tone="slate">Records not shared</Badge>}</div>
                    <div className="flex flex-wrap gap-2">
                      <Link to={`/doctor/appointments/${appt.id}`}><Button>Open Appointment</Button></Link>
                      <Button variant="secondary" className="!text-red-700" loading={busy === `appt-${appt.id}`} onClick={() => cancel(appt)}>Cancel</Button>
                    </div>
                  </>
                )}
                {selected.status !== 'booked' && (
                  <div className="flex flex-wrap gap-2">
                    {selected.status === 'open'
                      ? <Button variant="secondary" loading={busy === `slot-${selected.id}`} onClick={() => setStatus(selected, 'blocked')}>Block This Time</Button>
                      : <Button loading={busy === `slot-${selected.id}`} onClick={() => setStatus(selected, 'open')}>Reopen</Button>}
                    <Button variant="ghost" onClick={() => remove(selected)}>Remove</Button>
                  </div>
                )}
              </div>
            </Card>
          )}

          <Card>
            <CardHeader title="Add Availability" subtitle="Times are split into consultation slots" />
            <form onSubmit={addAvailability} className="grid grid-cols-2 gap-3 px-6 pb-6">
              <div className="col-span-2"><Field label="Date" id="a-date"><Input id="a-date" type="date" min={today} value={avail.date} onChange={(e) => setAvail({ ...avail, date: e.target.value })} required /></Field></div>
              <Field label="From" id="a-start"><Input id="a-start" type="time" value={avail.start} onChange={(e) => setAvail({ ...avail, start: e.target.value })} required /></Field>
              <Field label="To" id="a-end"><Input id="a-end" type="time" value={avail.end} onChange={(e) => setAvail({ ...avail, end: e.target.value })} required /></Field>
              <div className="col-span-2"><Field label="Consultation length" id="a-dur">
                <Select id="a-dur" value={avail.duration} onChange={(e) => setAvail({ ...avail, duration: Number(e.target.value) })}>
                  {DURATIONS.map((m) => <option key={m} value={m}>{m} minutes</option>)}
                </Select></Field></div>
              <div className="col-span-2"><Button type="submit" className="w-full" loading={busy === 'avail'}>Add Availability</Button></div>
            </form>
          </Card>

          <Card>
            <CardHeader title="Block Time" subtitle="Free slots in this period stop being offered. For a whole day, use 00:00 to 23:59." />
            <form onSubmit={blockTime} className="grid grid-cols-2 gap-3 px-6 pb-6">
              <div className="col-span-2"><Field label="Date" id="b-date"><Input id="b-date" type="date" value={block.date} onChange={(e) => setBlock({ ...block, date: e.target.value })} required /></Field></div>
              <Field label="From" id="b-start"><Input id="b-start" type="time" value={block.start} onChange={(e) => setBlock({ ...block, start: e.target.value })} required /></Field>
              <Field label="To" id="b-end"><Input id="b-end" type="time" value={block.end} onChange={(e) => setBlock({ ...block, end: e.target.value })} required /></Field>
              <div className="col-span-2"><Button type="submit" variant="secondary" className="w-full" loading={busy === 'block'}>Block Time</Button></div>
            </form>
          </Card>
        </div>
      </div>
    </div>
  )
}
