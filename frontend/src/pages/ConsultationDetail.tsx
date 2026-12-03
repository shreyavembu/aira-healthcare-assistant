import { ArrowLeft, ClipboardList, MessageSquare, Printer, RotateCcw, Stethoscope, Trash2, UserRound } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import AssessmentCard from '../components/AssessmentCard'
import ChatMessage from '../components/ChatMessage'
import Disclaimer from '../components/Disclaimer'
import DoctorRecommendation from '../components/DoctorRecommendation'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorBox, RiskBadge, Spinner, Textarea } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { cap, doctorName, formatDate, languageName } from '../lib/format'
import type { Appointment, ConsultationDetail as Detail } from '../lib/types'
import { AppointmentStatus, DoctorNotes } from './Appointments'

/** Health assessment / results screen for a consultation (patients, and doctors reviewing). */
export default function ConsultationDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
  const [c, setC] = useState<Detail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const [visits, setVisits] = useState<Appointment[]>([])

  useEffect(() => {
    api.get<Detail>(`/consultations/${id}`).then((d) => { setC(d); setNote(d.doctor_note ?? '') }).catch((e) => setError(e.message))
    if (user?.role === 'patient') {  // appointments booked from this consultation, with the doctor's notes once completed
      api.get<Appointment[]>('/appointments').then((r) => setVisits(r.filter((a) => a.consultation_id === Number(id) && a.status !== 'cancelled'))).catch(() => {})
    }
  }, [id])

  if (error) return <div className="p-8"><ErrorBox message={error} /></div>
  if (!c) return <Spinner />
  const latest = c.assessments.at(-1)
  const isStaff = user?.role !== 'patient'

  const saveNote = async () => {
    setSaving(true)
    try { setC(await api.post<Detail>(`/doctor/consultations/${c.id}/review`, { note })) } catch (e) { setError((e as Error).message) } finally { setSaving(false) }
  }
  const continueConversation = async () => {
    try {
      await api.post(`/consultations/${c.id}/reopen`)
      navigate(`/consult/${c.id}`)
    } catch (e) { setError((e as Error).message) }
  }
  const remove = async () => {
    if (!confirm('Delete this consultation permanently? This cannot be undone.')) return
    await api.del(`/consultations/${c.id}`)
    navigate('/consultations')
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <button onClick={() => navigate(-1)} className="mb-4 flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800 print:hidden"><ArrowLeft className="h-4 w-4" /> Back</button>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-[28px] font-semibold leading-tight text-slate-900">{cap(c.title)}</h1>
            <RiskBadge level={c.risk_level} />
            <Badge tone={c.status === 'active' ? 'brand' : 'slate'}>{c.status === 'active' ? 'In progress' : 'Completed'}</Badge>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            {isStaff && <><strong className="text-slate-700">{c.patient_name}</strong> · </>}
            {formatDate(c.started_at, true)} · {c.message_count} messages · {languageName(c.language)}
          </p>
        </div>
        <div className="flex gap-2 print:hidden">
          {c.status === 'active' && !isStaff && <Link to={`/consult/${c.id}`}><Button><MessageSquare className="h-4 w-4" /> Continue</Button></Link>}
          {c.status === 'completed' && !isStaff && <Button onClick={continueConversation}><RotateCcw className="h-4 w-4" /> Continue This Conversation</Button>}
          <Button variant="secondary" onClick={() => window.print()}><Printer className="h-4 w-4" /> Print</Button>
          {!isStaff && <Button variant="ghost" onClick={remove} aria-label="Delete consultation"><Trash2 className="h-4 w-4" /></Button>}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-6 lg:col-span-3">
          <Card>
            <CardHeader title="Consultation Summary" icon={<ClipboardList className="h-5 w-5" />} />
            <div className="space-y-4 px-6 pb-5 pt-2 text-sm">
              <div><div className="text-xs text-slate-500">Presenting complaint</div><p className="mt-1 text-slate-800">{c.presenting_complaint ?? '·'}</p></div>
              <div><div className="text-xs text-slate-500">Summary</div><p className="mt-1 text-slate-800">{c.summary ?? '·'}</p></div>
              <div>
                <div className="mb-1.5 text-xs text-slate-500">Symptoms</div>
                {c.symptoms.length ? (
                  <table className="w-full text-left text-sm">
                    <thead className="text-xs text-slate-500"><tr><th className="py-1 font-medium">Symptom</th><th className="font-medium">Duration</th><th className="font-medium">Severity</th><th className="font-medium">Onset</th></tr></thead>
                    <tbody className="divide-y divide-slate-100">
                      {c.symptoms.map((s) => <tr key={s.id}><td className="py-1.5 text-slate-900">{cap(s.name)}</td><td>{s.duration ?? '·'}</td><td>{s.severity ?? '·'}</td><td>{s.onset ?? '·'}</td></tr>)}
                    </tbody>
                  </table>
                ) : <p className="text-slate-400">No symptoms extracted.</p>}
              </div>
            </div>
          </Card>

          <Card>
            <CardHeader title="Conversation" subtitle="Full transcript" icon={<MessageSquare className="h-5 w-5" />} />
            <div className="space-y-5 px-5 py-5">
              {c.messages.length ? c.messages.map((m) => <ChatMessage key={m.id} m={m} />) : <p className="text-sm text-slate-400">No messages.</p>}
            </div>
          </Card>
        </div>

        <div className="space-y-6 lg:col-span-2">
          <Card>
            <CardHeader title="Health Assessment" subtitle={c.assessments.length > 1 ? `Latest of ${c.assessments.length} assessments` : 'AI-assisted, not a diagnosis'} icon={<Stethoscope className="h-5 w-5" />} />
            <div className="px-6 pb-5 pt-2">
              {latest ? <AssessmentCard a={latest} /> : <EmptyState icon={<Stethoscope className="h-6 w-6" />} title="No assessment yet" text="AIRA was still gathering information when this consultation ended." />}
            </div>
          </Card>

          <Card>
            <CardHeader title="Doctor Recommendation" subtitle="Suggested type of doctor + verified directory listings" icon={<UserRound className="h-5 w-5" />} />
            <div className="px-6 pb-5 pt-2"><DoctorRecommendation rec={c.recommendation} bookingFor={isStaff ? undefined : c.id} /></div>
          </Card>

          {!isStaff && visits.length > 0 && (
            <Card>
              <CardHeader title="Doctor Appointments" subtitle="Booked from this consultation" />
              <ul className="divide-y divide-slate-100 px-6 pb-4">
                {visits.map((a) => (
                  <li key={a.id} className="py-3 text-sm">
                    <div className="flex flex-wrap items-center gap-2"><span className="font-medium text-slate-900">{doctorName(a.doctor.full_name)}</span>
                      <span className="text-slate-500">{formatDate(a.starts_at, true)}</span><AppointmentStatus a={a} /></div>
                    {a.status === 'completed' && <DoctorNotes a={a} />}
                  </li>
                ))}
              </ul>
            </Card>
          )}

          {(isStaff || c.doctor_note) && (
            <Card>
              <CardHeader title="Doctor Review" subtitle={c.reviewed_at ? `Reviewed ${formatDate(c.reviewed_at, true)}` : 'Not yet reviewed'} />
              <div className="space-y-3 px-6 pb-5 pt-2">
                {isStaff ? (
                  <>
                    <Textarea rows={4} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Clinical review note for the patient's record…" aria-label="Doctor note" />
                    <Button onClick={saveNote} loading={saving} disabled={!note.trim()}>Save review</Button>
                  </>
                ) : <p className="whitespace-pre-wrap text-sm text-slate-800">{c.doctor_note}</p>}
              </div>
            </Card>
          )}
          <Disclaimer compact />
        </div>
      </div>
    </div>
  )
}
