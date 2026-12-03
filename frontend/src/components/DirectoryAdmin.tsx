import { BadgeCheck, Plus, UserRound, X } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../lib/api'
import type { DirectoryDoctor, SpecialtyInfo } from '../lib/types'
import { VerificationBadge } from './DoctorRecommendation'
import { Button, Card, CardHeader, ErrorBox, Field, Input, Select, Spinner } from './ui'
import { doctorName } from '../lib/format'

const EMPTY = { full_name: '', specialty_code: 'general_medicine', qualifications: '', registration_number: '', hospital: '', address: '',
  city: '', state: '', phone: '', email: '', consultation_info: '', languages: '', verification_status: 'unverified' }

/** Admin: maintain the doctor directory. New entries start 'unverified'; 'Verify' requires a registration number + source. */
export default function DirectoryAdmin() {
  const [rows, setRows] = useState<DirectoryDoctor[] | null>(null)
  const [specialties, setSpecialties] = useState<SpecialtyInfo[]>([])
  const [form, setForm] = useState<typeof EMPTY | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = () => api.get<DirectoryDoctor[]>('/admin/doctors').then(setRows).catch((e) => setError(e.message))
  useEffect(() => { load(); api.get<SpecialtyInfo[]>('/specialties').then(setSpecialties).catch(() => {}) }, [])

  const save = async (e: FormEvent) => {
    e.preventDefault()
    if (!form) return
    setBusy(true); setError(null)
    const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v === '' ? null : v]))
    try { await api.post('/admin/doctors', body); setForm(null); load() } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  const verify = async (d: DirectoryDoctor) => {
    const source = prompt(`How were ${d.full_name}'s details verified?\n(e.g. "State Medical Council register, reg. no. checked on ${new Date().toISOString().slice(0, 10)}")`)
    if (!source) return
    try { await api.post(`/admin/doctors/${d.id}/verify`, { verification_source: source }); load() } catch (err) { setError((err as Error).message) }
  }
  const deactivate = async (d: DirectoryDoctor) => {
    if (!confirm(`Remove ${d.full_name} from the directory? (The record is deactivated, not deleted.)`)) return
    await api.del(`/admin/doctors/${d.id}`); load()
  }
  const f = (k: keyof typeof EMPTY) => ({ id: `dir-${k}`, value: form?.[k] ?? '', onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm((x) => x && { ...x, [k]: e.target.value }) })

  return (
    <Card className="lg:col-span-3">
      <CardHeader title="Doctor Directory" icon={<UserRound className="h-5 w-5" />}
        subtitle="Only VERIFIED listings and clearly labelled DEMO records are shown to patients. Unverified entries stay hidden."
        action={!form && <Button variant="secondary" onClick={() => setForm({ ...EMPTY })}><Plus className="h-4 w-4" /> Add listing</Button>} />
      <div className="space-y-3 px-6 pb-5 pt-2">
        <ErrorBox message={error} />
        {form && (
          <form onSubmit={save} className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
            <div className="flex items-center justify-between"><span className="text-sm font-semibold">New directory listing</span>
              <button type="button" onClick={() => setForm(null)} aria-label="Cancel" className="rounded p-1 text-slate-400 hover:bg-slate-200"><X className="h-4 w-4" /></button></div>
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="Full name" id="dir-full_name"><Input {...f('full_name')} required /></Field>
              <Field label="Specialty" id="dir-specialty_code"><Select {...f('specialty_code')}>{specialties.map((s) => <option key={s.code} value={s.code}>{s.name}</option>)}</Select></Field>
              <Field label="Medical registration no." id="dir-registration_number" hint="Required to verify"><Input {...f('registration_number')} /></Field>
              <Field label="Qualifications" id="dir-qualifications"><Input {...f('qualifications')} placeholder="e.g. MBBS, MD" /></Field>
              <Field label="Hospital / clinic" id="dir-hospital"><Input {...f('hospital')} /></Field>
              <Field label="City" id="dir-city"><Input {...f('city')} /></Field>
              <Field label="Address" id="dir-address"><Input {...f('address')} /></Field>
              <Field label="Phone" id="dir-phone"><Input {...f('phone')} /></Field>
              <Field label="Email" id="dir-email"><Input type="email" {...f('email')} /></Field>
              <Field label="Consultation details" id="dir-consultation_info"><Input {...f('consultation_info')} placeholder="Timings, appointment process" /></Field>
              <Field label="Languages" id="dir-languages"><Input {...f('languages')} /></Field>
              <Field label="Record type" id="dir-verification_status">
                <Select {...f('verification_status')}><option value="unverified">Real doctor, awaiting verification</option><option value="demo">Demo / fictional (testing only)</option></Select>
              </Field>
            </div>
            <Button type="submit" loading={busy}>Save listing</Button>
          </form>
        )}
        {!rows ? <Spinner /> : (
          <div className="max-h-96 overflow-auto">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-white text-xs text-slate-500"><tr><th className="py-2">Name</th><th>Specialty</th><th>City</th><th>Status</th><th /></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((d) => (
                  <tr key={d.id} className={d.is_active ? '' : 'opacity-50'}>
                    <td className="py-2"><div className="font-medium text-slate-900">{doctorName(d.full_name)}</div><div className="text-xs text-slate-500">{d.hospital}{d.registration_number ? ` · Reg. ${d.registration_number}` : ''}</div></td>
                    <td className="text-slate-600">{d.specialty}</td>
                    <td className="text-slate-600">{d.city ?? '·'}</td>
                    <td>{d.is_active ? <VerificationBadge status={d.verification_status} /> : <span className="text-xs">Inactive</span>}</td>
                    <td className="space-x-1 whitespace-nowrap text-right">
                      {d.is_active && d.verification_status === 'unverified' && <Button variant="secondary" className="!px-2 !py-1 text-xs" onClick={() => verify(d)}><BadgeCheck className="h-3.5 w-3.5" />Verify</Button>}
                      {d.is_active && <Button variant="ghost" className="!px-2 !py-1 text-xs" onClick={() => deactivate(d)}>Remove</Button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Card>
  )
}
