import { ArrowLeft, ClipboardList, FileText, HeartPulse, User } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Badge, Card, CardHeader, ErrorBox, RiskBadge, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { cap, formatDate } from '../lib/format'
import type { ConsultationSummary, History, Patient, Report } from '../lib/types'

interface Record_ { profile: Patient; history: History; consultations: ConsultationSummary[]; reports: Report[] }

export default function DoctorPatient() {
  const { id } = useParams()
  const [r, setR] = useState<Record_ | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { api.get<Record_>(`/doctor/patients/${id}`).then(setR).catch((e) => setError(e.message)) }, [id])
  if (error) return <div className="p-8"><ErrorBox message={error} /></div>
  if (!r) return <Spinner />
  const p = r.profile

  const openReport = async (rep: Report) => window.open(await api.fileUrl(`/reports/${rep.id}/file`), '_blank')

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <Link to="/doctor/patients" className="mb-4 flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" /> Patients</Link>
      <h1 className="text-[28px] font-semibold leading-tight text-slate-900">{p.full_name}</h1>
      <p className="mt-1 text-sm text-slate-500">{[p.age != null && `${p.age} years`, p.gender && cap(p.gender), p.blood_group && `Blood ${p.blood_group}`, p.email].filter(Boolean).join(' · ')}</p>
      <p className="mt-1 text-xs text-slate-400">Access to this record is audit-logged.</p>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <div className="space-y-6">
          <Card>
            <CardHeader title="Profile" icon={<User className="h-5 w-5" />} />
            <dl className="grid grid-cols-2 gap-3 px-6 pb-5 pt-2 text-sm">
              {[['Height', p.height_cm && `${p.height_cm} cm`], ['Weight', p.weight_kg && `${p.weight_kg} kg`], ['Smoking', p.smoking_status], ['Alcohol', p.alcohol_use],
                ['Phone', p.phone], ['Emergency contact', [p.emergency_contact_name, p.emergency_contact_phone].filter(Boolean).join(' ')]].map(([k, v]) => (
                <div key={k as string}><dt className="text-xs text-slate-500">{k}</dt><dd className="text-slate-800">{v || '·'}</dd></div>
              ))}
            </dl>
          </Card>
          <Card>
            <CardHeader title="Medical History" icon={<HeartPulse className="h-5 w-5" />} />
            <div className="space-y-3 px-6 pb-5 pt-2 text-sm">
              <div><div className="mb-1 text-xs text-slate-500">Conditions</div>
                <div className="flex flex-wrap gap-1">{r.history.conditions.length ? r.history.conditions.map((c) => <Badge key={c.id} tone={c.status === 'resolved' ? 'slate' : 'violet'}>{c.name} · {c.status}</Badge>) : <span className="text-slate-400">None</span>}</div></div>
              <div><div className="mb-1 text-xs text-slate-500">Medications</div>
                <ul className="space-y-0.5">{r.history.medications.length ? r.history.medications.map((m) => <li key={m.id}>{m.name} {m.dosage} {m.frequency && `· ${m.frequency}`} {!m.active && <span className="text-slate-400">(stopped)</span>}</li>) : <li className="text-slate-400">None</li>}</ul></div>
              <div><div className="mb-1 text-xs text-slate-500">Allergies</div>
                <div className="flex flex-wrap gap-1">{r.history.allergies.length ? r.history.allergies.map((a) => <Badge key={a.id} tone="amber">{a.substance}{a.reaction && ` · ${a.reaction}`}</Badge>) : <span className="text-slate-400">None</span>}</div></div>
            </div>
          </Card>
        </div>
        <div className="space-y-6 lg:col-span-2">
          <Card>
            <CardHeader title="Consultations" icon={<ClipboardList className="h-5 w-5" />} />
            <ul className="divide-y divide-slate-100">
              {r.consultations.length === 0 && <li className="px-6 pb-5 pt-2 text-sm text-slate-400">No consultations.</li>}
              {r.consultations.map((c) => (
                <li key={c.id}>
                  <Link to={`/consultations/${c.id}`} className="flex items-center gap-3 px-6 py-3 hover:bg-slate-50">
                    <span className="w-24 shrink-0 text-sm text-slate-500">{formatDate(c.started_at)}</span>
                    <div className="min-w-0 flex-1"><div className="font-medium text-slate-900">{cap(c.title)}</div><div className="truncate text-sm text-slate-500">{c.summary}</div></div>
                    {c.reviewed_at && <Badge tone="violet">Reviewed</Badge>}
                    <RiskBadge level={c.risk_level} />
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
          <Card>
            <CardHeader title="Reports" icon={<FileText className="h-5 w-5" />} />
            <ul className="divide-y divide-slate-100">
              {r.reports.length === 0 && <li className="px-6 pb-5 pt-2 text-sm text-slate-400">No reports.</li>}
              {r.reports.map((rep) => (
                <li key={rep.id} className="flex items-center justify-between px-6 py-3 text-sm">
                  <span><span className="font-medium text-slate-900">{rep.title}</span> <span className="text-slate-500">· {cap(rep.report_type)} · {formatDate(rep.report_date ?? rep.uploaded_at)}</span></span>
                  <button onClick={() => openReport(rep)} className="text-brand-700 hover:underline">Open</button>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  )
}
