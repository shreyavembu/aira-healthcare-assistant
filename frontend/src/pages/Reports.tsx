import { FileText } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorBox, Field, Input, PageHeader, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { formatDate } from '../lib/format'
import type { Report } from '../lib/types'

/** Reports, kept simple: upload a PDF, see exactly what aira could read from it, and ask aira about it. */
export default function Reports() {
  const [items, setItems] = useState<Report[] | null>(null)
  const [title, setTitle] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [uploading, setUploading] = useState(false)
  const [openText, setOpenText] = useState<number | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()

  const load = () => api.get<Report[]>('/reports').then(setItems).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])

  const upload = async (e: FormEvent) => {
    e.preventDefault()
    if (!file) return setError('Choose a PDF to upload.')
    setUploading(true)
    setError(null)
    const fd = new FormData()
    fd.append('file', file)
    fd.append('title', title.trim() || file.name.replace(/\.pdf$/i, ''))
    fd.append('report_type', 'lab')
    try {
      const r = await api.upload<Report>('/reports', fd)
      setTitle('')
      setFile(null)
      if (fileRef.current) fileRef.current.value = ''
      await load()
      setOpenText(r.id)
    } catch (err) { setError((err as Error).message) } finally { setUploading(false) }
  }

  const ask = (r: Report) => navigate('/consult/new', {
    state: { ask: `Please explain my report "${r.title}" in simple words. Which values are outside the reference range, and what should I do next?` },
  })
  const open = async (r: Report) => {
    try { window.open(await api.fileUrl(`/reports/${r.id}/file`), '_blank') } catch (e) { setError((e as Error).message) }
  }
  const remove = async (r: Report) => {
    if (!confirm(`delete "${r.title}"? this cannot be undone.`)) return
    try { await api.del(`/reports/${r.id}`); load() } catch (e) { setError((e as Error).message) }
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
      <PageHeader title="Medical Reports" subtitle="Upload a lab report as a PDF. AIRA reads the text and can explain the values printed in it." />
      <ErrorBox message={error} />

      <Card className="mt-4">
        <form onSubmit={upload} className="grid gap-4 px-6 py-5 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
          <Field label="PDF report" id="f">
            <label htmlFor="f" className="flex cursor-pointer items-center gap-3 rounded-xl border border-dashed border-slate-300 bg-slate-50 px-4 py-2.5 text-sm hover:bg-brand-50">
              <span className="font-medium text-brand-700">Choose PDF</span>
              <span className="truncate text-slate-500">{file ? file.name : 'No file chosen'}</span>
            </label>
            <input ref={fileRef} id="f" type="file" accept=".pdf,application/pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="sr-only" />
          </Field>
          <Field label="Title (optional)" id="t"><Input id="t" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Thyroid test, Nov 2026" /></Field>
          <Button type="submit" loading={uploading}>Upload</Button>
        </form>
        <p className="px-6 pb-5 text-xs text-slate-500">
          PDF only, up to 15 MB. AIRA can read PDFs that contain text, such as reports downloaded from a lab website.
          Scanned PDFs and photos cannot be read, because AIRA has no text recognition (OCR).
        </p>
      </Card>

      <Card className="mt-6">
        <CardHeader title="Your Reports" />
        {!items ? <Spinner /> : items.length === 0 ? (
          <EmptyState icon={<FileText />} title="No reports yet" text="Uploaded reports are linked to your account only." />
        ) : (
          <ul className="divide-y divide-slate-100 pb-2">
            {items.map((r) => (
              <li key={r.id} className="px-6 py-4">
                <div className="flex flex-wrap items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium text-slate-900">{r.title}</span>
                      {r.has_text ? <Badge tone="brand">Readable</Badge> : <Badge tone="amber">No readable text</Badge>}
                    </div>
                    <div className="mt-0.5 text-xs text-slate-500">{r.original_filename} · {formatDate(r.report_date ?? r.uploaded_at)}</div>
                    {!r.has_text && <p className="mt-1.5 text-xs text-amber-800">AIRA could not find any text in this file, so it cannot explain it. It may be a scanned or photographed report.</p>}
                  </div>
                  <div className="flex flex-wrap items-center gap-1 text-xs">
                    {r.has_text && <Button onClick={() => ask(r)} className="!px-3 !py-1.5 !text-xs">Ask AIRA</Button>}
                    {r.has_text && <button onClick={() => setOpenText(openText === r.id ? null : r.id)} className="rounded-lg px-2.5 py-1.5 text-slate-600 hover:bg-slate-100">{openText === r.id ? 'Hide text' : 'Show text'}</button>}
                    <button onClick={() => open(r)} className="rounded-lg px-2.5 py-1.5 text-slate-600 hover:bg-slate-100">Open file</button>
                    <button onClick={() => remove(r)} className="rounded-lg px-2.5 py-1.5 text-slate-500 hover:bg-red-50 hover:text-red-700">Delete</button>
                  </div>
                </div>
                {r.has_text && <ValueCheck values={r.values ?? []} />}
                {openText === r.id && r.text && (
                  <div className="mt-3">
                    <div className="mb-1 text-xs text-slate-500">The text AIRA read from this file</div>
                    <pre className="max-h-80 overflow-auto whitespace-pre-wrap rounded-xl bg-slate-50 p-3 font-mono text-xs leading-relaxed text-slate-700">{r.text}</pre>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}

/** Deterministic comparison of printed values with printed ranges (done by the server, not by the AI). */
export function ValueCheck({ values }: { values: { name: string; result: string; reference: string; status: string }[] }) {
  const outside = values.filter((v) => ['high', 'low', 'outside reference'].includes(v.status))
  const missing = values.filter((v) => v.status === 'missing result')
  const normal = values.filter((v) => v.status === 'within range')
  if (!values.length) return <p className="mt-2 text-xs text-slate-500">AIRA could not match any values to printed reference ranges in this file. Ask AIRA to go through it with you.</p>
  return (
    <div className="mt-3 space-y-1.5 text-sm">
      {outside.length > 0 && (
        <div className="rounded-xl bg-amber-50 px-3 py-2 text-amber-900">
          <span className="text-xs text-amber-800">Outside the printed range: </span>
          {outside.map((v) => `${v.name} ${v.result} (${v.status === 'outside reference' ? 'reference ' + v.reference : v.status + ', range ' + v.reference})`).join(' · ')}
        </div>
      )}
      {missing.length > 0 && <div className="text-xs text-slate-600">No result printed for: {missing.map((v) => v.name).join(', ')}</div>}
      {normal.length > 0 && <div className="text-xs text-slate-500">Within range: {normal.map((v) => v.name).join(', ')}</div>}
      <div className="text-xs text-slate-400">This check compares the numbers printed in the report with the ranges printed next to them. It is not a diagnosis.</div>
    </div>
  )
}
