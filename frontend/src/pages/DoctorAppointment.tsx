import { ArrowLeft, CheckCircle2, Lock } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Badge, Button, Card, CardHeader, ErrorBox, Field, Input, RiskBadge, Spinner, Textarea } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { cap, displayName, formatDate, formatLongDay, formatTime, localDay } from '../lib/format'
import type { AppointmentWorkspace, Report } from '../lib/types'
import { AppointmentStatus } from './Appointments'
import { ValueCheck } from './Reports'

/**
 * Doctor workspace for one appointment.
 * Left: what the patient shared (AI-generated content is labelled as such). Right: the doctor's own clinical notes.
 */
export default function DoctorAppointment() {
  const { id } = useParams()
  const { user } = useAuth()
  const [w, setW] = useState<AppointmentWorkspace | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [notes, setNotes] = useState({ clinical_observations: '', doctor_assessment: '', follow_up_instructions: '', follow_up_date: '' })

  const load = useCallback(() => api.get<AppointmentWorkspace>(`/doctor/appointments/${id}/workspace`).then((r) => {
    setW(r)
    const a = r.appointment
    setNotes({ clinical_observations: a.clinical_observations ?? '', doctor_assessment: a.doctor_assessment ?? '',
      follow_up_instructions: a.follow_up_instructions ?? '', follow_up_date: a.follow_up_date ?? '' })
  }).catch((e) => setError(e.message)), [id])
  useEffect(() => { load() }, [load])

  if (error && !w) return <div className="p-8"><ErrorBox message={error} /></div>
  if (!w) return <Spinner />
  const a = w.appointment
  const c = w.consultation
  const assessment = c?.assessments?.[c.assessments.length - 1]
  const editable = a.status !== 'cancelled'

  const save = async (alsoComplete: boolean) => {
    setBusy(alsoComplete ? 'complete' : 'save'); setError(null); setNotice(null)
    try {
      await api.put(`/doctor/appointments/${a.id}/notes`, { ...notes, follow_up_date: notes.follow_up_date || null })
      if (alsoComplete) await api.post(`/doctor/appointments/${a.id}/complete`)
      setNotice(alsoComplete ? 'Appointment completed. The patient can now see your assessment and follow-up instructions.' : 'Notes saved.')
      await load()
    } catch (e) { setError((e as Error).message) } finally { setBusy(null) }
  }
  const openReport = async (r: Report) => window.open(await api.fileUrl(`/reports/${r.id}/file`), '_blank')

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <Link to="/doctor/calendar" className="mb-4 flex w-fit items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" /> My Calendar</Link>
      <p className="text-sm font-semibold text-brand-700">Doctor Workspace</p>
      <div className="mt-1 flex flex-wrap items-center gap-3">
        <h1 className="text-[28px] font-semibold leading-tight text-slate-900">{a.patient?.full_name}</h1>
        <AppointmentStatus a={a} />
      </div>
      <p className="mt-1 text-[15px] text-slate-600">
        {formatLongDay(a.starts_at)}, {formatTime(a.starts_at)}–{formatTime(a.ends_at)}
        {a.patient?.age != null && <> · {a.patient.age} years</>}{a.patient?.gender && <> · {cap(a.patient.gender)}</>}
      </p>
      <p className="mt-1 text-xs text-slate-400">Access to this appointment is audit-logged.</p>

      <div className="mt-6 grid gap-6 lg:grid-cols-5 [&>*]:min-w-0">
        <div className="space-y-6 lg:col-span-3">
          <Card>
            <CardHeader title="Reason for Visit" subtitle="In the patient's own words" />
            <p className="px-6 pb-5 text-[15px] text-slate-800">{a.reason ?? 'No reason given.'}</p>
          </Card>

          {!w.records_access ? (
            <Card className="p-6">
              <div className="flex items-start gap-3 text-sm text-slate-600">
                <Lock className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" aria-hidden />
                <p>The patient did not share their AIRA records for this appointment, and has not given general consent to share them with doctors.
                  Only the reason above is available.</p>
              </div>
            </Card>
          ) : (
            <>
              <p className="text-sm text-slate-500" data-testid="records-access">
                {w.records_access === 'appointment' ? 'The patient shared their AIRA records with you for this appointment.' : 'The patient has consented to share their AIRA records with doctors.'}
              </p>
              {c && (
                <Card>
                  <CardHeader title="AIRA Consultation" subtitle={`${cap(c.title)} · ${formatDate(c.started_at)}`}
                    action={<Badge tone="slate">AI-generated · not a diagnosis</Badge>} />
                  <div className="space-y-4 px-6 pb-6 text-sm" data-testid="ai-consultation">
                    <div><div className="text-slate-500">Presenting complaint</div><div className="text-slate-900">{c.presenting_complaint ?? '·'}</div></div>
                    {c.summary && <div><div className="text-slate-500">AI summary</div><div className="text-slate-900">{c.summary}</div></div>}
                    {c.symptoms.length > 0 && (
                      <div><div className="mb-1 text-slate-500">Symptoms reported</div>
                        <div className="flex flex-wrap gap-1.5">{c.symptoms.map((s) => <Badge key={s.id}>{[cap(s.name), s.duration].filter(Boolean).join(' · ')}</Badge>)}</div></div>
                    )}
                    <div className="flex items-center gap-2"><span className="text-slate-500">Preliminary risk</span><RiskBadge level={c.risk_level} /></div>
                    {assessment?.possible_conditions && assessment.possible_conditions.length > 0 && (
                      <div><div className="mb-1 text-slate-500">Possible explanations suggested by AIRA</div>
                        <ul className="space-y-1">{assessment.possible_conditions.map((p) => <li key={p.name} className="text-slate-800">{p.name} <span className="text-slate-500">({p.likelihood} likelihood)</span></li>)}</ul></div>
                    )}
                    {assessment?.red_flags && assessment.red_flags.length > 0 && (
                      <div className="rounded-xl bg-red-50 px-3 py-2 text-red-800">Warning signs detected by the safety rules: {assessment.red_flags.map((f) => f.title).join(', ')}</div>
                    )}
                    <Link to={`/consultations/${c.id}`} className="inline-block font-medium text-brand-700 hover:underline">Open the full consultation and transcript</Link>
                  </div>
                </Card>
              )}
              {w.history && (
                <Card>
                  <CardHeader title="Health Record" subtitle="As recorded by the patient in AIRA" />
                  <dl className="grid gap-4 px-6 pb-6 text-sm sm:grid-cols-3">
                    <div><dt className="mb-1 text-slate-500">Conditions</dt><dd className="text-slate-800">{w.history.conditions.filter((x) => !x.duplicate_of).map((x) => x.name).join(', ') || 'None recorded'}</dd></div>
                    <div><dt className="mb-1 text-slate-500">Medications</dt><dd className="text-slate-800">{w.history.medications.filter((x) => x.active && !x.duplicate_of).map((x) => [x.name, x.dosage].filter(Boolean).join(' ')).join(', ') || 'None recorded'}</dd></div>
                    <div><dt className="mb-1 text-slate-500">Allergies</dt><dd className="text-slate-800">{w.history.allergies.filter((x) => !x.duplicate_of).map((x) => x.substance).join(', ') || 'None recorded'}</dd></div>
                  </dl>
                </Card>
              )}
              {w.previous_consultations.length > 0 && (
                <Card>
                  <CardHeader title="Previous Consultations" subtitle="Most recent first" />
                  <ul className="divide-y divide-slate-100 pb-2">
                    {w.previous_consultations.map((pc) => (
                      <li key={pc.id}><Link to={`/consultations/${pc.id}`} className="flex items-center gap-4 px-6 py-3 hover:bg-slate-50">
                        <span className="w-24 shrink-0 text-xs text-slate-500">{formatDate(pc.started_at)}</span>
                        <span className="min-w-0 flex-1"><span className="block font-medium text-slate-900">{cap(pc.title)}</span>
                          <span className="block truncate text-sm text-slate-500">{pc.summary ?? pc.presenting_complaint}</span></span>
                        <RiskBadge level={pc.risk_level} />
                      </Link></li>
                    ))}
                  </ul>
                </Card>
              )}
              <Card>
                <CardHeader title="Medical Reports" subtitle="Values are checked against the ranges printed on each report" />
                {w.reports.length === 0 ? <p className="px-6 pb-5 text-sm text-slate-400">No reports uploaded.</p> : (
                  <ul className="divide-y divide-slate-100 pb-2">
                    {w.reports.map((r) => (
                      <li key={r.id} className="px-6 py-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-medium text-slate-900">{r.title} <span className="text-xs font-normal text-slate-500">· {formatDate(r.report_date ?? r.uploaded_at)}</span></span>
                          <Button variant="secondary" className="!px-3 !py-1" onClick={() => openReport(r)}>Open Original</Button>
                        </div>
                        {r.has_text && <ValueCheck values={r.values ?? []} />}
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </>
          )}
        </div>

        <div className="space-y-6 lg:col-span-2">
          <Card>
            <CardHeader title="Clinical Notes" subtitle={`Written by ${displayName(user)}`} />
            <div className="space-y-4 px-6 pb-6">
              <Field label="Clinical observations" id="obs" hint="Private: visible to doctors only, never to the patient.">
                <Textarea id="obs" rows={4} value={notes.clinical_observations} disabled={!editable}
                  onChange={(e) => setNotes({ ...notes, clinical_observations: e.target.value })} />
              </Field>
              <Field label="Assessment" id="ass" hint="Shared with the patient when the appointment is completed.">
                <Textarea id="ass" rows={3} value={notes.doctor_assessment} disabled={!editable}
                  onChange={(e) => setNotes({ ...notes, doctor_assessment: e.target.value })} />
              </Field>
              <Field label="Follow-up instructions" id="fu" hint="Shared with the patient when the appointment is completed.">
                <Textarea id="fu" rows={3} value={notes.follow_up_instructions} disabled={!editable}
                  onChange={(e) => setNotes({ ...notes, follow_up_instructions: e.target.value })} />
              </Field>
              <Field label="Recommended follow-up date (optional)" id="fud">
                <Input id="fud" type="date" min={localDay(new Date())} value={notes.follow_up_date} disabled={!editable}
                  onChange={(e) => setNotes({ ...notes, follow_up_date: e.target.value })} />
              </Field>
              {notice && <p className="rounded-xl bg-brand-50 px-3.5 py-2.5 text-sm text-brand-900" role="status">{notice}</p>}
              <ErrorBox message={error} />
              {editable ? (
                <div className="flex flex-wrap gap-2">
                  <Button variant="secondary" loading={busy === 'save'} onClick={() => save(false)}>Save Notes</Button>
                  {a.status === 'booked' && <Button loading={busy === 'complete'} onClick={() => save(true)}><CheckCircle2 className="h-4 w-4" /> Mark as Completed</Button>}
                </div>
              ) : <p className="text-sm text-slate-500">This appointment was cancelled{a.cancel_reason ? `: ${a.cancel_reason}` : '.'}</p>}
              {a.completed_at && <p className="text-xs text-slate-500">Completed {formatDate(a.completed_at, true)}. You can still amend the notes.</p>}
              <p className="text-xs text-slate-500">You remain responsible for diagnosis and treatment decisions. AIRA's content is preliminary and AI-generated.</p>
            </div>
          </Card>
        </div>
      </div>
    </div>
  )
}
