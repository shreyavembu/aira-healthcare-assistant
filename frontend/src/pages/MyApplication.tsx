import { BadgeCheck, FileText, History as HistoryIcon, Upload } from 'lucide-react'
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import ApplicationHistory from '../components/ApplicationHistory'
import DocumentPicker, { type PickedDocument } from '../components/DocumentPicker'
import { Badge, Button, Card, CardHeader, ErrorBox, Field, Input, PageHeader, Spinner, Textarea } from '../components/ui'
import { DOCTOR_STATUS, formatBytes } from '../lib/access'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { formatDate } from '../lib/format'
import type { DoctorApplication, RegistrationOptions } from '../lib/types'

/** A doctor's own credential application: status, reason, documents, history, uploads and resubmission. */
export default function MyApplication() {
  const { user, refresh } = useAuth()
  const [app, setApp] = useState<DoctorApplication | null>(null)
  const [options, setOptions] = useState<RegistrationOptions | null>(null)
  const [docs, setDocs] = useState<PickedDocument[]>([])
  const [fix, setFix] = useState({ note: '', phone: '', registration_number: '', qualifications: '', years_experience: '' })
  const [msg, setMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  const load = useCallback(async () => {
    const a = await api.get<DoctorApplication>('/doctor-application')
    setApp(a)
    setFix({ note: '', phone: a.phone ?? '', registration_number: a.registration_number ?? '', qualifications: a.qualifications ?? '',
      years_experience: a.years_experience?.toString() ?? '' })
    if (user && a.status !== user.doctor_status) refresh().catch(() => {})  // keep navigation in step with a new decision
  }, [user, refresh])

  useEffect(() => {
    load().catch((e) => setError(e.message))
    api.get<RegistrationOptions>('/doctor-application/options').then(setOptions).catch(() => {})
  }, [load])

  const upload = async () => {
    if (!docs.length) return
    setBusy('upload'); setError(null); setMsg(null)
    const fd = new FormData()
    docs.forEach((d) => { fd.append('document_types', d.type); fd.append('documents', d.file) })
    try {
      setApp(await api.upload<DoctorApplication>('/doctor-application/documents', fd))
      setDocs([])
      setMsg('Documents added to your application.')
    } catch (e) { setError((e as Error).message) } finally { setBusy(null) }
  }

  const resubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!app) return
    setBusy('resubmit'); setError(null); setMsg(null)
    const body: Record<string, unknown> = { note: fix.note.trim() || null }
    if (fix.phone !== (app.phone ?? '')) body.phone = fix.phone
    if (fix.registration_number !== (app.registration_number ?? '')) body.registration_number = fix.registration_number
    if (fix.qualifications !== (app.qualifications ?? '')) body.qualifications = fix.qualifications
    if (fix.years_experience !== (app.years_experience?.toString() ?? '')) body.years_experience = Number(fix.years_experience)
    try {
      setApp(await api.post<DoctorApplication>('/doctor-application/resubmit', body))
      await refresh()
      setMsg('Thank you. Your application is back with the administrator for review.')
    } catch (e) { setError((e as Error).message) } finally { setBusy(null) }
  }

  if (!app) return <div className="p-8">{error ? <ErrorBox message={error} /> : <Spinner />}</div>
  const st = DOCTOR_STATUS[app.status] ?? DOCTOR_STATUS.not_submitted

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <PageHeader title="My Application" subtitle="Your credential review for AIRA's clinical features" />
      <div className="space-y-6">
        <ErrorBox message={error} />
        {msg && <div role="status" className="rounded-2xl bg-brand-50 px-4 py-3 text-sm text-brand-800">{msg}</div>}

        <Card>
          <div className="flex flex-col gap-3 p-6 sm:flex-row sm:items-start">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-slate-100 text-slate-700"><BadgeCheck className="h-5 w-5" /></div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-semibold text-slate-900">Application Status</h2>
                <Badge tone={st.tone}><span data-testid="application-status">{st.label}</span></Badge>
              </div>
              <p className="mt-1 text-sm text-slate-600">{st.text}</p>
              {app.status_reason && (app.status === 'rejected' || app.status === 'needs_info' || app.status === 'suspended') && (
                <div className="mt-3 rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-900">
                  <div className="text-xs font-medium uppercase tracking-wide text-amber-700">{app.status === 'needs_info' ? 'Administrator’s request' : 'Reason given'}</div>
                  <p className="mt-1 whitespace-pre-wrap">{app.status_reason}</p>
                </div>
              )}
              <p className="mt-3 text-xs text-slate-500">
                Approval means an AIRA administrator reviewed your details and documents. AIRA is not connected to an official medical council register.
              </p>
            </div>
          </div>
        </Card>

        {app.can_resubmit && (
          <Card>
            <CardHeader title="Respond to the Request" subtitle="Add any documents asked for above, correct details if needed, then resubmit." />
            <form onSubmit={resubmit} className="grid gap-4 px-6 pb-6 sm:grid-cols-2">
              <Field label="Mobile number" id="f-phone"><Input id="f-phone" value={fix.phone} onChange={(e) => setFix({ ...fix, phone: e.target.value })} /></Field>
              <Field label="Registration number" id="f-reg"><Input id="f-reg" value={fix.registration_number} onChange={(e) => setFix({ ...fix, registration_number: e.target.value })} /></Field>
              <Field label="Qualifications" id="f-qual"><Input id="f-qual" value={fix.qualifications} onChange={(e) => setFix({ ...fix, qualifications: e.target.value })} /></Field>
              <Field label="Years of experience" id="f-years"><Input id="f-years" type="number" min={0} max={70} value={fix.years_experience} onChange={(e) => setFix({ ...fix, years_experience: e.target.value })} /></Field>
              <div className="sm:col-span-2">
                <Field label="Message to the administrator (optional)" id="f-note">
                  <Textarea id="f-note" rows={3} value={fix.note} onChange={(e) => setFix({ ...fix, note: e.target.value })} />
                </Field>
              </div>
              <div className="sm:col-span-2"><Button type="submit" loading={busy === 'resubmit'}>Resubmit Application</Button></div>
            </form>
          </Card>
        )}

        <div className="grid gap-6 lg:grid-cols-5">
          <Card className="lg:col-span-3">
            <CardHeader title="Details and Documents" icon={<FileText className="h-5 w-5" />} />
            <dl className="grid grid-cols-1 gap-x-6 gap-y-3 px-6 text-sm sm:grid-cols-2">
              {[
                ['Registration no.', app.registration_number], ['Medical council', app.medical_council], ['Qualifications', app.qualifications],
                ['Specialisation', app.specialty?.name], ['Experience', app.years_experience != null ? `${app.years_experience} years` : null],
                ['Mobile', app.phone], ['Practice', [app.hospital, app.city].filter(Boolean).join(', ')], ['Submitted', formatDate(app.submitted_at, true)],
              ].map(([k, v]) => <div key={k as string}><dt className="text-xs text-slate-500">{k}</dt><dd className={`text-slate-800 ${k === 'Registration no.' ? 'keep-case' : ''}`}>{v || '·'}</dd></div>)}
            </dl>
            <ul className="mx-6 mt-5 divide-y divide-slate-100 rounded-2xl bg-slate-50 text-sm" aria-label="uploaded documents">
              {app.documents.length === 0 && <li className="px-4 py-3 text-slate-500">No documents yet.</li>}
              {app.documents.map((d) => (
                <li key={d.id} className="flex items-center gap-3 px-4 py-2.5">
                  <FileText className="h-4 w-4 text-slate-400" />
                  <div className="min-w-0 flex-1"><div className="keep-case truncate text-slate-800">{d.original_filename}</div>
                    <div className="text-xs text-slate-500">{d.doc_type_label} · {formatBytes(d.size_bytes)} · {formatDate(d.uploaded_at)}</div></div>
                </li>
              ))}
            </ul>
            {app.can_edit && options ? (
              <div className="space-y-3 p-6">
                <div className="text-sm font-medium text-slate-800">Add documents</div>
                <DocumentPicker options={options} value={docs} onChange={setDocs} existing={app.documents.length} defaultType="other" />
                <Button onClick={upload} loading={busy === 'upload'} disabled={!docs.length}><Upload className="h-4 w-4" /> Upload</Button>
              </div>
            ) : <div className="h-6" />}
          </Card>
          <Card className="lg:col-span-2">
            <CardHeader title="History" icon={<HistoryIcon className="h-5 w-5" />} />
            <div className="px-6 pb-6"><ApplicationHistory events={app.history} /></div>
          </Card>
        </div>
      </div>
    </div>
  )
}
