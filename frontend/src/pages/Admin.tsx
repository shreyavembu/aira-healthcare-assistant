import { BookOpen, RefreshCw, ScrollText, Trash2, Upload, UserPlus, Users } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import DirectoryAdmin from '../components/DirectoryAdmin'
import SystemStatus from '../components/SystemStatus'
import { Badge, Button, Card, CardHeader, ErrorBox, Field, Input, PageHeader, Select, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { ROLE_LABEL, cap, doctorName, formatDate } from '../lib/format'
import type { User } from '../lib/types'

interface Audit { id: number; user_id: number | null; action: string; resource_type: string | null; resource_id: string | null; ip_address: string | null; details: Record<string, unknown> | null; created_at: string }

export default function Admin() {
  const { user: me } = useAuth()
  const [users, setUsers] = useState<User[] | null>(null)
  const [audit, setAudit] = useState<Audit[] | null>(null)
  const BLANK = { full_name: '', email: '', password: '', role: 'doctor', specialty_code: 'general_medicine', registration_number: '', city: '' }
  const [form, setForm] = useState(BLANK)
  const [msg, setMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  const load = () => {
    api.get<User[]>('/admin/users').then(setUsers).catch((e) => setError(e.message))
    api.get<Audit[]>('/admin/audit?limit=60').then(setAudit).catch(() => {})
  }
  useEffect(load, [])

  const run = async (key: string, fn: () => Promise<string>) => {
    setBusy(key); setError(null); setMsg(null)
    try { setMsg(await fn()); load() } catch (e) { setError((e as Error).message) } finally { setBusy(null) }
  }

  const createUser = (e: FormEvent) => {
    e.preventDefault()
    const body = form.role === 'doctor'
      ? { ...form, registration_number: form.registration_number || null, city: form.city || null }
      : { full_name: form.full_name, email: form.email, password: form.password, role: form.role }
    run('create', async () => {
      await api.post('/admin/users', body); setForm(BLANK)
      return form.role === 'doctor' ? 'Doctor account created with a PENDING credential application. The doctor confirms their email at first sign-in, uploads documents under My application, and you approve it under Doctor applications.' : 'Admin account created.'
    })
  }
  const toggle = (u: User) => run(`u${u.id}`, async () => { await api.patch(`/admin/users/${u.id}`, { is_active: !u.is_active }); return `${u.email} ${u.is_active ? 'deactivated' : 'activated'}.` })
  const reindex = (force: boolean) => run('reindex', async () => {
    const s = await api.post<{ documents: number; chunks: number; skipped: number }>(`/knowledge/reindex?force=${force}`)
    return `Knowledge base indexed: ${s.documents} documents (${s.chunks} chunks), ${s.skipped} unchanged.`
  })
  const uploadDoc = (file: File) => run('doc', async () => {
    const fd = new FormData(); fd.append('file', file)
    const r = await api.upload<{ doc_key: string; chunks: number }>('/knowledge/documents', fd)
    return `Added "${r.doc_key}" (${r.chunks} chunks) to the knowledge base.`
  })
  const purge = () => run('purge', async () => {
    const r = await api.post<{ deleted: number; retention_days: number }>('/admin/retention/purge')
    return `Retention policy applied: ${r.deleted} audit entries older than ${r.retention_days} days removed.`
  })

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <PageHeader title="Administration" subtitle="Users, knowledge base, audit log and data retention." />
      {msg && <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{msg}</div>}
      <ErrorBox message={error} />
      <div className="mt-4 grid gap-6 lg:grid-cols-3 [&>*]:min-w-0">
        <Card className="lg:col-span-2">
          <CardHeader title="Users" icon={<Users className="h-5 w-5" />} />
          {!users ? <Spinner /> : (
            <div className="max-h-96 overflow-auto">
              <table className="w-full text-left text-sm">
                <thead className="sticky top-0 bg-white text-xs text-slate-500"><tr><th className="px-5 py-2">Name</th><th>Role</th><th>Created</th><th>Status</th><th className="pr-5" /></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="px-5 py-2"><div className="font-medium text-slate-900">{u.role === 'doctor' ? doctorName(u.full_name) : u.full_name}</div><div className="text-xs text-slate-500">{u.email}</div></td>
                      <td><Badge tone={u.role === 'admin' ? 'violet' : u.role === 'doctor' ? 'blue' : 'slate'}>{ROLE_LABEL[u.role] ?? u.role}</Badge></td>
                      <td className="text-slate-500">{formatDate(u.created_at)}</td>
                      <td>{u.is_active ? <Badge tone="brand">Active</Badge> : <Badge>Disabled</Badge>}</td>
                      <td className="pr-5 text-right">{u.id !== me?.id && <Button variant="ghost" onClick={() => toggle(u)} loading={busy === `u${u.id}`} className="!px-2 !py-1 text-xs">{u.is_active ? 'Disable' : 'Enable'}</Button>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
        <Card>
          <CardHeader title="Add Staff Account" icon={<UserPlus className="h-5 w-5" />} />
          <form onSubmit={createUser} className="space-y-3 px-6 pb-5 pt-2">
            <Field label="Full name" id="an"><Input id="an" required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></Field>
            <Field label="Email" id="ae"><Input id="ae" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
            <Field label="Temporary password" id="ap"><Input id="ap" type="password" minLength={8} required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
            <Field label="Role" id="ar" hint="Patients register themselves so that consent comes from them."><Select id="ar" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}><option value="doctor">Doctor</option><option value="admin">Admin</option></Select></Field>
            {form.role === 'doctor' && <>
              <Field label="Specialty" id="as"><Select id="as" value={form.specialty_code} onChange={(e) => setForm({ ...form, specialty_code: e.target.value })}>
                {['general_medicine', 'pulmonology', 'cardiology', 'dermatology', 'ent', 'gastroenterology', 'neurology', 'endocrinology', 'urology_nephrology', 'obstetrics_gynaecology', 'paediatrics', 'orthopaedics', 'psychiatry', 'ophthalmology'].map((c) => <option key={c} value={c}>{c === 'ent' ? 'ENT' : c.split('_').map(cap).join(c.startsWith('general') ? ' ' : ' / ')}</option>)}
              </Select></Field>
              <Field label="Medical registration no. (optional)" id="arn"><Input id="arn" value={form.registration_number} onChange={(e) => setForm({ ...form, registration_number: e.target.value })} /></Field>
              <Field label="City (optional)" id="ac"><Input id="ac" value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} /></Field>
            </>}
            <Button type="submit" loading={busy === 'create'} className="w-full">Create Account</Button>
          </form>
        </Card>

        <Card>
          <CardHeader title="Knowledge Base" icon={<BookOpen className="h-5 w-5" />} subtitle="Embed documents into the Qdrant vector DB" />
          <div className="space-y-3 px-6 pb-5 pt-2">
            <Button variant="secondary" className="w-full" onClick={() => reindex(false)} loading={busy === 'reindex'}><RefreshCw className="h-4 w-4" /> Index new / changed documents</Button>
            <Button variant="ghost" className="w-full" onClick={() => reindex(true)} disabled={busy === 'reindex'}>Force full re-index</Button>
            <label className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-slate-300 px-4 py-3 text-sm text-slate-600 hover:border-brand-400 hover:bg-brand-50">
              <Upload className="h-4 w-4" /> {busy === 'doc' ? 'Uploading…' : 'Add .md / .txt document'}
              <input type="file" accept=".md,.txt" className="hidden" onChange={(e) => e.target.files?.[0] && uploadDoc(e.target.files[0])} />
            </label>
          </div>
        </Card>
        <Card>
          <CardHeader title="Data Retention" icon={<Trash2 className="h-5 w-5" />} />
          <div className="space-y-3 px-6 pb-5 pt-2 text-sm text-slate-600">
            <p>Apply the audit-log retention policy (configured via <code>AIRA_AUDIT_RETENTION_DAYS</code>).</p>
            <Button variant="secondary" onClick={purge} loading={busy === 'purge'} className="w-full">Apply retention policy</Button>
          </div>
        </Card>
        <SystemStatus />
        <DirectoryAdmin />

        <Card className="lg:col-span-3">
          <CardHeader title="Audit Log" subtitle="Most recent security-relevant events" icon={<ScrollText className="h-5 w-5" />} />
          {!audit ? <Spinner /> : (
            <div className="max-h-96 overflow-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-white text-slate-500"><tr><th className="px-5 py-2">Time</th><th>User</th><th>Action</th><th>Resource</th><th>IP</th><th className="pr-5">Details</th></tr></thead>
                <tbody className="divide-y divide-slate-100 font-mono">
                  {audit.map((a) => (
                    <tr key={a.id}>
                      <td className="whitespace-nowrap px-5 py-1.5 text-slate-500">{formatDate(a.created_at, true)}</td>
                      <td>{a.user_id ?? '·'}</td>
                      <td className="text-slate-900">{a.action}</td>
                      <td>{a.resource_type ? `${a.resource_type}#${a.resource_id ?? ''}` : '·'}</td>
                      <td>{a.ip_address ?? '·'}</td>
                      <td className="max-w-xs truncate pr-5 text-slate-500">{a.details ? JSON.stringify(a.details) : ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </div>
  )
}
