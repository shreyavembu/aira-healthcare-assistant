import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import AuthShell from '../components/AuthShell'
import { Button, ErrorBox, Field, Input, Select } from '../components/ui'
import { useAuth } from '../lib/auth'
import { LANGUAGES } from '../lib/format'

export default function Register() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({
    full_name: '', email: '', password: '', date_of_birth: '', gender: '', preferred_language: 'en',
    consent_data_processing: false, consent_share_with_doctors: false,
  })
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm({ ...form, [k]: e.target.type === 'checkbox' ? (e.target as HTMLInputElement).checked : e.target.value })

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    if (!form.consent_data_processing) return setError('Please accept the data-processing consent to use AIRA.')
    setLoading(true)
    try {
      const res = await register({ ...form, date_of_birth: form.date_of_birth || null, gender: form.gender || null })
      navigate('/verify-email', { replace: true, state: { email: res.email, message: res.message, sent: res.email_sent } })
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthShell>
      <h2 className="text-2xl font-semibold text-slate-900">Create Your Patient Account</h2>
      <p className="mt-1 text-sm text-slate-500">It takes a minute. You can add your medical history later.</p>
      <form onSubmit={submit} className="mt-8 space-y-4">
        <ErrorBox message={error} />
        <Field label="Full name" id="name"><Input id="name" required value={form.full_name} onChange={set('full_name')} autoComplete="name" /></Field>
        <Field label="Email" id="email"><Input id="email" type="email" required value={form.email} onChange={set('email')} autoComplete="email" /></Field>
        <Field label="Password" id="pw" hint="At least 8 characters.">
          <Input id="pw" type="password" required minLength={8} value={form.password} onChange={set('password')} autoComplete="new-password" />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Date of birth" id="dob"><Input id="dob" type="date" value={form.date_of_birth} onChange={set('date_of_birth')} max={new Date().toISOString().slice(0, 10)} /></Field>
          <Field label="Gender" id="gender">
            <Select id="gender" value={form.gender} onChange={set('gender')}>
              <option value="">Prefer not to say</option><option value="female">Female</option><option value="male">Male</option><option value="other">Other</option>
            </Select>
          </Field>
        </div>
        <Field label="Preferred language" id="lang">
          <Select id="lang" value={form.preferred_language} onChange={set('preferred_language')}>
            {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
          </Select>
        </Field>
        <fieldset className="space-y-3 rounded-2xl bg-slate-100/70 p-4">
          <legend className="px-1 pt-3 text-sm font-medium text-slate-700">Consent</legend>
          <label className="flex gap-3 text-sm text-slate-700">
            <input type="checkbox" className="mt-0.5 h-4 w-4 accent-brand-600" checked={form.consent_data_processing} onChange={set('consent_data_processing')} />
            <span><strong>Required:</strong> I consent to AIRA storing and processing my health information to provide AI-assisted health guidance. I understand AIRA is a prototype and not a substitute for a doctor.</span>
          </label>
          <label className="flex gap-3 text-sm text-slate-700">
            <input type="checkbox" className="mt-0.5 h-4 w-4 accent-brand-600" checked={form.consent_share_with_doctors} onChange={set('consent_share_with_doctors')} />
            <span><strong>Optional:</strong> Allow doctors using AIRA to review my records and consultations. You can change this later.</span>
          </label>
        </fieldset>
        <Button type="submit" loading={loading} className="w-full">Create account</Button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-500">
        Already have an account? <Link to="/login" className="font-medium text-brand-700 hover:underline">Sign in</Link>
      </p>
      <p className="mt-2 text-center text-sm text-slate-500">
        Are you a doctor? <Link to="/for-doctors/register" className="font-medium text-brand-700 hover:underline">Apply through AIRA for doctors</Link>
      </p>
    </AuthShell>
  )
}
