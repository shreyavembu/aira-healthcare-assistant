import { CheckCircle2, Lock, ShieldCheck, User } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Button, Card, CardHeader, ErrorBox, Field, Input, PageHeader, Select, Spinner, Textarea } from '../components/ui'
import { api } from '../lib/api'
import { formatDate, LANGUAGES } from '../lib/format'
import type { Patient } from '../lib/types'

const FIELDS = ['full_name', 'date_of_birth', 'gender', 'phone', 'address', 'city', 'blood_group', 'height_cm', 'weight_kg', 'preferred_language',
  'emergency_contact_name', 'emergency_contact_phone', 'smoking_status', 'alcohol_use', 'notes'] as const

export default function Profile() {
  const [p, setP] = useState<Patient | null>(null)
  const [form, setForm] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [saving, setSaving] = useState(false)

  const hydrate = (data: Patient) => {
    setP(data)
    setForm(Object.fromEntries(FIELDS.map((k) => [k, data[k] == null ? '' : String(data[k])])))
  }
  useEffect(() => { api.get<Patient>('/patients/me').then(hydrate).catch((e) => setError(e.message)) }, [])

  const save = async (e: FormEvent) => {
    e.preventDefault()
    setSaving(true); setError(null); setSaved(false)
    const body: Record<string, unknown> = {}
    for (const k of FIELDS) {
      const v = form[k]
      body[k] = v === '' ? null : (k === 'height_cm' || k === 'weight_kg') ? Number(v) : v
    }
    try { hydrate(await api.patch<Patient>('/patients/me', body)); setSaved(true) } catch (err) { setError((err as Error).message) } finally { setSaving(false) }
  }

  const toggleShare = async () => {
    if (!p) return
    try { hydrate(await api.patch<Patient>('/patients/me', { consent_share_with_doctors: !p.consent_share_with_doctors })) } catch (err) { setError((err as Error).message) }
  }

  if (!p) return error ? <div className="p-8"><ErrorBox message={error} /></div> : <Spinner />
  const f = (k: string) => ({ id: k, value: form[k] ?? '', onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value }) })
  const bmi = p.height_cm && p.weight_kg ? (p.weight_kg / (p.height_cm / 100) ** 2).toFixed(1) : null

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <PageHeader title="profile and consent" subtitle={`${p.email} · member since ${formatDate(p.created_at)}`} />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Personal & health profile" subtitle="Age, lifestyle and body measurements help AIRA give relevant guidance." icon={<User className="h-5 w-5" />} />
          <form onSubmit={save} className="space-y-4 px-5 py-5">
            <ErrorBox message={error} />
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Full name" id="full_name"><Input {...f('full_name')} required /></Field>
              <Field label="Date of birth" id="date_of_birth" hint={p.age != null ? `Age ${p.age}` : undefined}><Input type="date" {...f('date_of_birth')} /></Field>
              <Field label="Gender" id="gender"><Select {...f('gender')}><option value="">Prefer not to say</option><option value="female">Female</option><option value="male">Male</option><option value="other">Other</option></Select></Field>
              <Field label="Preferred language" id="preferred_language"><Select {...f('preferred_language')}>{LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}</Select></Field>
              <Field label="Phone" id="phone"><Input type="tel" {...f('phone')} /></Field>
              <Field label="Blood group" id="blood_group"><Select {...f('blood_group')}><option value="">Unknown</option>{['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'].map((b) => <option key={b}>{b}</option>)}</Select></Field>
              <Field label="Height (cm)" id="height_cm"><Input type="number" min={20} max={280} {...f('height_cm')} /></Field>
              <Field label="Weight (kg)" id="weight_kg" hint={bmi ? `BMI ${bmi}` : undefined}><Input type="number" min={1} max={500} step="0.1" {...f('weight_kg')} /></Field>
              <Field label="Smoking" id="smoking_status"><Select {...f('smoking_status')}><option value="">Not specified</option><option value="never">Never</option><option value="former">Former smoker</option><option value="current">Current smoker</option></Select></Field>
              <Field label="Alcohol" id="alcohol_use"><Select {...f('alcohol_use')}><option value="">Not specified</option><option value="none">None</option><option value="occasional">Occasional</option><option value="regular">Regular</option></Select></Field>
              <Field label="Emergency contact name" id="emergency_contact_name"><Input {...f('emergency_contact_name')} /></Field>
              <Field label="Emergency contact phone" id="emergency_contact_phone"><Input type="tel" {...f('emergency_contact_phone')} /></Field>
            </div>
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="sm:col-span-2"><Field label="Address" id="address"><Input {...f('address')} /></Field></div>
              <Field label="City" id="city" hint="Used to show nearby doctors first"><Input {...f('city')} /></Field>
            </div>
            <Field label="Other notes for AIRA" id="notes"><Textarea rows={2} {...f('notes')} /></Field>
            <div className="flex items-center gap-3">
              <Button type="submit" loading={saving}>Save profile</Button>
              {saved && <span className="flex items-center gap-1 text-sm text-emerald-600"><CheckCircle2 className="h-4 w-4" /> Saved</span>}
            </div>
          </form>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Consent" icon={<ShieldCheck className="h-5 w-5" />} subtitle={p.consent_updated_at ? `Updated ${formatDate(p.consent_updated_at, true)}` : undefined} />
            <div className="space-y-4 px-6 pb-5 pt-2 text-sm">
              <div className="flex gap-3">
                <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-500" />
                <div><div className="font-medium text-slate-900">Data processing</div><p className="text-slate-500">Required to use AIRA. Granted at registration.</p></div>
              </div>
              <div className="flex items-start gap-3">
                <input id="share" type="checkbox" className="mt-0.5 h-5 w-5 accent-brand-600" checked={p.consent_share_with_doctors} onChange={toggleShare} />
                <label htmlFor="share"><div className="font-medium text-slate-900">Share with doctors</div><p className="text-slate-500">Allow doctors using AIRA to view your records and review consultations. Every access is audit-logged.</p></label>
              </div>
            </div>
          </Card>
          <Card>
            <CardHeader title="Your data" icon={<Lock className="h-5 w-5" />} />
            <ul className="space-y-2 px-6 pb-5 pt-2 text-sm text-slate-600">
              <li>• Stored locally on this machine (PostgreSQL + local file storage).</li>
              <li>• Passwords are hashed with bcrypt; access uses signed tokens.</li>
              <li>• You can delete consultations, reports and history entries at any time.</li>
              <li>• AI processing runs on a local model, your data is not sent to a cloud AI service.</li>
            </ul>
          </Card>
        </div>
      </div>
    </div>
  )
}
