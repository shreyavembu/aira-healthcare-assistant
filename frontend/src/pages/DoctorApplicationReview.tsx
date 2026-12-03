import { ArrowLeft, Eye, FileText, History as HistoryIcon, ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import ApplicationHistory from '../components/ApplicationHistory'
import { Badge, Button, Card, CardHeader, ErrorBox, Field, Spinner, Textarea } from '../components/ui'
import { DOCTOR_STATUS, formatBytes } from '../lib/access'
import { api } from '../lib/api'
import { cap, doctorName, formatDate } from '../lib/format'
import type { DoctorApplication, DoctorDocument } from '../lib/types'

const KEEP_CASE = ['Email', 'Registration no.']  // shown exactly as entered (the interface is otherwise lowercase)

const ACTIONS: Record<string, { label: string; path: string; variant: 'primary' | 'secondary' | 'danger'; reason: 'required' | 'optional' | 'none'; prompt?: string }> = {
  approve: { label: 'Approve', path: 'approve', variant: 'primary', reason: 'none' },
  request_info: { label: 'Request More Information', path: 'request-info', variant: 'secondary', reason: 'required', prompt: 'What does the doctor need to provide? They will see this message.' },
  reject: { label: 'Reject', path: 'reject', variant: 'danger', reason: 'required', prompt: 'Why is the application not approved? The doctor will see this reason.' },
  suspend: { label: 'Suspend Access', path: 'suspend', variant: 'danger', reason: 'required', prompt: 'Why is clinical access being suspended? The doctor will see this reason.' },
  reinstate: { label: 'Reinstate Access', path: 'reinstate', variant: 'primary', reason: 'none' },
}

/** Admin: one application, its documents (opened privately in the browser), history and decision buttons. */
export default function DoctorApplicationReview() {
  const { id } = useParams()
  const [app, setApp] = useState<DoctorApplication | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [pending, setPending] = useState<string | null>(null)  // action awaiting a reason / confirmation
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [preview, setPreview] = useState<{ doc: DoctorDocument; url: string } | null>(null)

  useEffect(() => {
    api.get<DoctorApplication>(`/admin/doctor-applications/${id}`).then(setApp).catch((e) => setError(e.message))
  }, [id])
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview.url) }, [preview])

  const open = async (d: DoctorDocument) => {
    setError(null)
    try {
      // fetched with the admin's token and shown from memory: the file never has a public URL
      setPreview({ doc: d, url: await api.fileUrl(`/admin/doctor-applications/${id}/documents/${d.id}`) })
    } catch (e) { setError((e as Error).message) }
  }

  const decide = async () => {
    if (!pending) return
    const a = ACTIONS[pending]
    if (a.reason === 'required' && reason.trim().length < 10) return setError('Please write a reason of at least 10 characters.')
    setBusy(true); setError(null); setMsg(null)
    try {
      const res = await api.post<DoctorApplication>(`/admin/doctor-applications/${id}/${a.path}`, { reason: reason.trim() || null })
      setApp(res)
      setMsg(`Done: application is now "${DOCTOR_STATUS[res.status]?.label ?? res.status}". ${res.email_sent ? 'The doctor has been emailed.' : 'The notification email could NOT be sent (see the backend log).'}`)
      setPending(null); setReason('')
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  if (!app) return <div className="p-8">{error ? <ErrorBox message={error} /> : <Spinner />}</div>
  const st = DOCTOR_STATUS[app.status]
  const act = pending ? ACTIONS[pending] : null

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <Link to="/admin/doctor-applications" className="mb-4 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" /> All applications</Link>
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <h1 className="text-[28px] font-semibold leading-tight text-slate-900">{doctorName(app.full_name)}</h1>
        <Badge tone={st?.tone ?? 'slate'}><span data-testid="review-status">{st?.label ?? app.status}</span></Badge>
        {!app.email_verified && <Badge tone="slate">Email not confirmed</Badge>}
        {app.account_active === false && <Badge tone="slate">Account disabled</Badge>}
      </div>

      <div className="space-y-6">
        <ErrorBox message={error} />
        {msg && <div role="status" className="rounded-2xl bg-brand-50 px-4 py-3 text-sm text-brand-800">{msg}</div>}

        <Card>
          <CardHeader title="Decision" icon={<ShieldCheck className="h-5 w-5" />}
            subtitle="Check the registration number against the certificate and, where possible, the council's public register" />
          <div className="space-y-4 px-6 pb-6">
            {app.status_reason && <p className="rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-700"><span className="text-slate-500">Latest reason: </span>{app.status_reason}</p>}
            {app.allowed_actions?.length ? (
              <div className="flex flex-wrap gap-2">
                {app.allowed_actions.map((k) => (
                  <Button key={k} variant={ACTIONS[k].variant} onClick={() => { setPending(k); setReason(''); setError(null) }}>{ACTIONS[k].label}</Button>
                ))}
              </div>
            ) : <p className="text-sm text-slate-500">No further decisions are possible for a {st?.label ?? app.status} application.</p>}
            {act && (
              <div className="rounded-2xl border border-slate-200 p-4">
                {act.reason !== 'none' ? (
                  <Field label={act.prompt ?? 'Reason'} id="decision-reason">
                    <Textarea id="decision-reason" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />
                  </Field>
                ) : <p className="text-sm text-slate-700">{pending === 'approve'
                  ? 'Approving gives this doctor access to consenting patients’ records and consultations, and lists them as verified in the doctor directory.'
                  : 'This restores the doctor’s clinical access.'}</p>}
                <div className="mt-3 flex gap-2">
                  <Button variant={act.variant} loading={busy} onClick={decide}>Confirm: {act.label}</Button>
                  <Button variant="ghost" onClick={() => setPending(null)}>Cancel</Button>
                </div>
              </div>
            )}
          </div>
        </Card>

        <div className="grid gap-6 lg:grid-cols-5">
          <div className="space-y-6 lg:col-span-3">
            <Card>
              <CardHeader title="Professional Information" />
              <dl className="grid grid-cols-1 gap-x-6 gap-y-3 px-6 pb-6 text-sm sm:grid-cols-2">
                {[
                  ['Email', app.email], ['Mobile', app.phone], ['Registration no.', app.registration_number], ['Medical council', app.medical_council],
                  ['Qualifications', app.qualifications], ['Specialisation', app.specialty?.name],
                  ['Experience', app.years_experience != null ? `${app.years_experience} years` : null], ['Practice', [app.hospital, app.city].filter(Boolean).join(', ')],
                  ['Submitted', formatDate(app.submitted_at, true)], ['Source', cap(app.source.replace(/_/g, ' '))],
                  ['Decided', app.decided_at ? `${formatDate(app.decided_at, true)}${app.decided_by ? ` by ${app.decided_by.name}` : ''}` : null],
                ].map(([k, v]) => <div key={k as string}><dt className="text-xs text-slate-500">{k}</dt><dd className={`break-words text-slate-800 ${KEEP_CASE.includes(k as string) ? 'keep-case' : ''}`}>{v || '·'}</dd></div>)}
              </dl>
            </Card>
            <Card>
              <CardHeader title="Documents" subtitle="Opened privately in your browser; every view is audit-logged" icon={<FileText className="h-5 w-5" />} />
              <ul className="divide-y divide-slate-100 pb-2 text-sm" aria-label="application documents">
                {app.documents.length === 0 && <li className="px-6 py-3 text-slate-500">No documents uploaded.</li>}
                {app.documents.map((d) => (
                  <li key={d.id} className="flex items-center gap-3 px-6 py-3">
                    <div className="min-w-0 flex-1">
                      <div className="keep-case truncate text-slate-800">{d.original_filename}</div>
                      <div className="text-xs text-slate-500">{d.doc_type_label} · {formatBytes(d.size_bytes)} · {formatDate(d.uploaded_at, true)}</div>
                    </div>
                    <Button variant="secondary" onClick={() => open(d)}><Eye className="h-4 w-4" /> View</Button>
                  </li>
                ))}
              </ul>
              {preview && (
                <div className="border-t border-slate-100 p-4">
                  <div className="mb-2 flex items-center justify-between text-sm">
                    <span className="keep-case truncate text-slate-700">{preview.doc.original_filename}</span>
                    <Button variant="ghost" onClick={() => setPreview(null)}>Close</Button>
                  </div>
                  {preview.doc.content_type === 'application/pdf'
                    ? <iframe title="document preview" src={preview.url} className="h-[560px] w-full rounded-xl bg-slate-100" />
                    : <img alt={preview.doc.original_filename} src={preview.url} className="max-h-[560px] w-full rounded-xl bg-slate-100 object-contain" />}
                </div>
              )}
            </Card>
          </div>
          <Card className="h-fit lg:col-span-2">
            <CardHeader title="Verification History" icon={<HistoryIcon className="h-5 w-5" />} />
            <div className="px-6 pb-6"><ApplicationHistory events={app.history} /></div>
          </Card>
        </div>
      </div>
    </div>
  )
}
