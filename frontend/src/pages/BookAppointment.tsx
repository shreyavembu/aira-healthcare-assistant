import clsx from 'clsx'
import { CalendarCheck, CalendarX2, CheckCircle2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Button, Card, CardHeader, EmptyState, ErrorBox, Label, PageHeader, Select, Spinner, Textarea } from '../components/ui'
import { api } from '../lib/api'
import { doctorName, formatDay, formatLongDay, formatTime, localDay } from '../lib/format'
import type { Appointment, BookableDoctor, ConsultationDetail, OpenSlot, SpecialtyInfo } from '../lib/types'

/** Patient: choose an approved doctor, a day and a time, then confirm. Nothing is booked until the patient confirms. */
export default function BookAppointment() {
  const [params] = useSearchParams()
  const consultationId = params.get('consultation') ? Number(params.get('consultation')) : null
  const [specialty, setSpecialty] = useState(params.get('specialty') ?? '')
  const [specialties, setSpecialties] = useState<SpecialtyInfo[]>([])
  const [doctors, setDoctors] = useState<BookableDoctor[] | null>(null)
  const [consultation, setConsultation] = useState<ConsultationDetail | null>(null)
  const [doctor, setDoctor] = useState<BookableDoctor | null>(null)
  const [slots, setSlots] = useState<OpenSlot[] | null>(null)
  const [day, setDay] = useState<string | null>(null)
  const [slot, setSlot] = useState<OpenSlot | null>(null)
  const [reason, setReason] = useState('')
  const [share, setShare] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [booked, setBooked] = useState<Appointment | null>(null)

  useEffect(() => { api.get<SpecialtyInfo[]>('/specialties').then(setSpecialties).catch(() => {}) }, [])
  useEffect(() => {
    if (!consultationId) return
    api.get<ConsultationDetail>(`/consultations/${consultationId}`).then((c) => {
      setConsultation(c)
      setReason((r) => r || `Follow-up on my AIRA consultation: ${c.title}`)
    }).catch(() => {})
  }, [consultationId])
  useEffect(() => {
    setDoctors(null); setDoctor(null)
    api.get<BookableDoctor[]>(`/appointments/doctors${specialty ? `?specialty=${encodeURIComponent(specialty)}` : ''}`)
      .then(setDoctors).catch((e) => { setError(e.message); setDoctors([]) })
  }, [specialty])
  const preselect = params.get('doctor')
  useEffect(() => {
    if (!preselect || !doctors || doctor) return
    const d = doctors.find((x) => x.id === Number(preselect))
    if (d) choose(d)
  }, [preselect, doctors])  // eslint-disable-line react-hooks/exhaustive-deps

  const choose = (d: BookableDoctor) => {
    setDoctor(d); setSlots(null); setDay(null); setSlot(null); setError(null)
    api.get<BookableDoctor & { slots: OpenSlot[] }>(`/appointments/doctors/${d.id}`).then((r) => {
      setSlots(r.slots)
      setDay(r.slots.length ? localDay(r.slots[0].starts_at) : null)
    }).catch((e) => setError(e.message))
  }

  const days = useMemo(() => [...new Set((slots ?? []).map((s) => localDay(s.starts_at)))], [slots])
  const daySlots = (slots ?? []).filter((s) => day && localDay(s.starts_at) === day)
  const emergency = consultation?.risk_level === 'emergency'

  const confirm = async () => {
    if (!slot) return
    setBusy(true); setError(null)
    try {
      setBooked(await api.post<Appointment>('/appointments', { slot_id: slot.id, reason, consultation_id: consultationId, share_records: share }))
    } catch (e) {
      setError((e as Error).message)
      if (doctor) choose(doctor)  // refresh: the time may just have been taken
    } finally { setBusy(false) }
  }

  if (booked) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-8 sm:px-6">
        <Card className="p-8">
          <CheckCircle2 className="h-7 w-7 text-brand-600" aria-hidden />
          <h1 className="mt-3 text-[28px] font-semibold leading-tight text-slate-900">Appointment Confirmed</h1>
          <p className="mt-2 text-[15px] text-slate-600" role="status">
            Your appointment with <strong className="font-semibold text-slate-900">{doctorName(booked.doctor.full_name)}</strong> is booked for{' '}
            <strong className="font-semibold text-slate-900">{formatLongDay(booked.starts_at)} at {formatTime(booked.starts_at)}</strong>.
          </p>
          <dl className="mt-5 grid gap-3 text-sm sm:grid-cols-2">
            <div><dt className="text-slate-500">Specialty</dt><dd className="text-slate-900">{booked.doctor.specialty ?? '·'}</dd></div>
            <div><dt className="text-slate-500">Place</dt><dd className="text-slate-900">{[booked.doctor.hospital, booked.doctor.city].filter(Boolean).join(', ') || '·'}</dd></div>
            <div className="sm:col-span-2"><dt className="text-slate-500">Reason</dt><dd className="text-slate-900">{booked.reason ?? '·'}</dd></div>
            <div className="sm:col-span-2"><dt className="text-slate-500">Records shared with the doctor</dt>
              <dd className="text-slate-900">{booked.share_records ? 'Yes, your AIRA consultations and reports' : 'No, only the reason above'}</dd></div>
          </dl>
          <p className="mt-5 text-sm text-slate-500">A confirmation has been sent to your email address. You can cancel under My Appointments.</p>
          <div className="mt-6 flex flex-wrap gap-2">
            <Link to="/appointments"><Button>View My Appointments</Button></Link>
            <Link to="/"><Button variant="secondary">Back to Dashboard</Button></Link>
          </div>
        </Card>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <PageHeader title="Book Appointment" subtitle="Choose an AIRA doctor, then a day and time that suit you." />

      {consultation && (
        <p className="-mt-4 mb-6 text-sm text-slate-600">
          Following your consultation <Link to={`/consultations/${consultation.id}`} className="font-medium text-brand-700 hover:underline">{consultation.title}</Link>
          {specialty && specialties.length > 0 && <> · suggested: {specialties.find((s) => s.code === specialty)?.name ?? specialty}</>}
        </p>
      )}
      {emergency && (
        <div className="mb-6 rounded-xl border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">
          This consultation found possible emergency warning signs. Do not wait for an appointment: call <strong>112</strong> or go to the nearest emergency department now.
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-5 [&>*]:min-w-0">
        <Card className="h-fit lg:col-span-2">
          <CardHeader title="1. Choose a Doctor" subtitle="Doctors whose credentials an AIRA administrator has approved" />
          <div className="px-6 pb-3">
            <Label htmlFor="spec">Specialty</Label>
            <Select id="spec" value={specialty} onChange={(e) => setSpecialty(e.target.value)}>
              <option value="">All specialties</option>
              {specialties.map((s) => <option key={s.code} value={s.code}>{s.name}</option>)}
            </Select>
          </div>
          {!doctors ? <Spinner /> : doctors.length === 0 ? (
            <EmptyState icon={<CalendarX2 />} title="No doctors available"
              text={specialty ? 'No approved AIRA doctor in this specialty is taking appointments yet. Try all specialties.' : 'No approved AIRA doctor is taking appointments yet.'}
              action={specialty ? <Button variant="secondary" onClick={() => setSpecialty('')}>Show All Specialties</Button> : undefined} />
          ) : (
            <ul className="divide-y divide-slate-100 pb-2" aria-label="doctors">
              {doctors.map((d) => (
                <li key={d.id}>
                  <button type="button" onClick={() => choose(d)} aria-pressed={doctor?.id === d.id}
                    className={clsx('w-full px-6 py-3.5 text-left transition-colors', doctor?.id === d.id ? 'bg-brand-50' : 'hover:bg-slate-50')}>
                    <div className="font-medium text-slate-900">{doctorName(d.full_name)}</div>
                    <div className="text-sm text-slate-600">{[d.specialty, d.qualifications].filter(Boolean).join(' · ')}</div>
                    <div className="mt-0.5 text-xs text-slate-500">
                      {[d.hospital, d.city].filter(Boolean).join(', ')}
                      {d.next_available ? <span className="text-brand-700"> · Next available {formatDay(d.next_available)}, {formatTime(d.next_available)}</span> : ' · No times available'}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <p className="border-t border-slate-100 px-6 py-3 text-xs text-slate-500">Approval is a manual review by an AIRA administrator, not an official medical-register check.</p>
        </Card>

        <Card className="h-fit lg:col-span-3">
          <CardHeader title="2. Choose a Time" subtitle={doctor ? doctorName(doctor.full_name) : 'Select a doctor first'} />
          <div className="space-y-5 px-6 pb-6">
            {!doctor ? <p className="text-sm text-slate-400">The doctor's free times appear here.</p>
              : !slots ? <Spinner />
              : slots.length === 0 ? <p className="text-sm text-slate-500">This doctor has no free times in the next two weeks.</p> : (
                <>
                  <div className="flex flex-wrap gap-2" role="group" aria-label="days">
                    {days.map((d) => (
                      <button key={d} type="button" onClick={() => { setDay(d); setSlot(null) }} aria-pressed={day === d}
                        className={clsx('rounded-xl border px-3 py-1.5 text-sm transition-colors',
                          day === d ? 'border-brand-700 bg-brand-700 text-white' : 'border-slate-200 bg-white text-slate-700 hover:border-brand-300 hover:bg-brand-50')}>
                        {formatDay(`${d}T12:00:00`)}
                      </button>
                    ))}
                  </div>
                  <div className="grid grid-cols-3 gap-2 sm:grid-cols-4" role="group" aria-label="times">
                    {daySlots.map((s) => (
                      <button key={s.id} type="button" onClick={() => setSlot(s)} aria-pressed={slot?.id === s.id}
                        className={clsx('rounded-xl border px-2 py-2 text-sm tabular-nums transition-colors',
                          slot?.id === s.id ? 'border-brand-700 bg-brand-100 font-semibold text-brand-900' : 'border-slate-200 bg-white text-slate-700 hover:border-brand-300 hover:bg-brand-50')}>
                        {formatTime(s.starts_at)}
                      </button>
                    ))}
                  </div>
                </>
              )}

            {slot && doctor && (
              <div className="space-y-4 border-t border-slate-100 pt-5">
                <h3 className="text-[17px] font-semibold text-slate-900">3. Confirm</h3>
                <p className="text-sm text-slate-700">
                  {doctorName(doctor.full_name)} · {formatLongDay(slot.starts_at)} at {formatTime(slot.starts_at)}–{formatTime(slot.ends_at)}
                </p>
                <div>
                  <Label htmlFor="reason">Reason for the appointment</Label>
                  <Textarea id="reason" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={2000}
                    placeholder="e.g. Cough for two weeks that is not improving" />
                </div>
                <label className="flex items-start gap-2.5 text-sm text-slate-700">
                  <input type="checkbox" className="mt-1 h-4 w-4 accent-brand-700" checked={share} onChange={(e) => setShare(e.target.checked)} />
                  <span>Share my AIRA consultations and medical reports with {doctorName(doctor.full_name)} for this appointment.
                    <span className="block text-xs text-slate-500">Optional. Without it, the doctor sees only the reason above.</span></span>
                </label>
                <ErrorBox message={error} />
                <Button onClick={confirm} loading={busy} disabled={emergency}><CalendarCheck className="h-4 w-4" /> Confirm Appointment</Button>
                <p className="text-xs text-slate-500">In an emergency, do not wait for an appointment: call 112.</p>
              </div>
            )}
            {!slot && <ErrorBox message={error} />}
          </div>
        </Card>
      </div>
    </div>
  )
}
