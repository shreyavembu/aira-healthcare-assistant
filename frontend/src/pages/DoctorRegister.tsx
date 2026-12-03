import clsx from 'clsx'
import { Check } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import AuthShell from '../components/AuthShell'
import DocumentPicker, { type PickedDocument } from '../components/DocumentPicker'
import { Button, ErrorBox, Field, Input, Select, Spinner } from '../components/ui'
import { api } from '../lib/api'
import type { RegisterResult, RegistrationOptions } from '../lib/types'

const STEPS = ['Account', 'Professional Details', 'Documents', 'Review']
const OTHER = '__other__'

/** "AIRA for doctors" registration: account -> professional details -> credential documents -> review & submit. */
export default function DoctorRegister() {
  const navigate = useNavigate()
  const [options, setOptions] = useState<RegistrationOptions | null>(null)
  const [step, setStep] = useState(0)
  const [form, setForm] = useState({
    full_name: '', email: '', password: '', confirm: '', phone: '',
    registration_number: '', medical_council: '', council_other: '', qualifications: '', specialty_code: '',
    years_experience: '', hospital: '', city: '',
  })
  const [docs, setDocs] = useState<PickedDocument[]>([])
  const [declaration, setDeclaration] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    api.get<RegistrationOptions>('/doctor-application/options').then(setOptions).catch((e) => setError(e.message))
  }, [])

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value })
  const council = form.medical_council === OTHER ? form.council_other.trim() : form.medical_council

  /** Checks for the current step; the server repeats every check. */
  const problem = (s: number): string | null => {
    if (s === 0) {
      if (form.full_name.trim().length < 3) return 'Enter your full name.'
      if (!/^\S+@\S+\.\S+$/.test(form.email)) return 'Enter a valid email address.'
      if (form.password.length < 8) return 'The password must have at least 8 characters.'
      if (form.password !== form.confirm) return 'The passwords do not match.'
      const digits = form.phone.replace(/\D/g, '')
      if (!/^\+?[0-9][0-9 -]{6,18}[0-9]$/.test(form.phone.trim()) || digits.length < 7 || digits.length > 15) return 'Enter a valid phone number.'
    }
    if (s === 1) {
      if (!/^[A-Za-z0-9][A-Za-z0-9/\-. ]{2,59}$/.test(form.registration_number.trim())) return 'Enter your medical registration number.'
      if (council.length < 3) return 'Select or enter your medical council.'
      if (form.qualifications.trim().length < 2) return 'Enter your qualifications.'
      if (!form.specialty_code) return 'Choose your specialisation.'
      const y = Number(form.years_experience)
      if (form.years_experience === '' || !Number.isInteger(y) || y < 0 || y > 70) return 'Years of experience must be a whole number from 0 to 70.'
    }
    if (s === 2) {
      if (!docs.some((d) => d.type === 'registration_certificate')) return 'Add your medical registration certificate.'
    }
    if (s === 3 && !declaration) return 'Please confirm the declaration.'
    return null
  }

  const next = (e: FormEvent) => {
    e.preventDefault()
    const p = problem(step)
    if (p) return setError(p)
    setError(null)
    if (step < STEPS.length - 1) return setStep(step + 1)
    submit()
  }

  const submit = async () => {
    setLoading(true)
    const fd = new FormData()
    const fields = { ...form, medical_council: council, declaration: String(declaration) } as Record<string, string>
    for (const k of ['full_name', 'email', 'password', 'phone', 'registration_number', 'medical_council', 'qualifications',
      'specialty_code', 'years_experience', 'hospital', 'city', 'declaration']) fd.append(k, k === 'password' ? fields[k] : fields[k].trim())
    docs.forEach((d) => { fd.append('document_types', d.type); fd.append('documents', d.file) })
    try {
      const res = await api.upload<RegisterResult>('/auth/register/doctor', fd)
      navigate('/verify-email', { replace: true, state: { email: res.email, message: res.message, sent: res.email_sent } })
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setLoading(false)
    }
  }

  if (!options) return <AuthShell variant="doctor">{error ? <ErrorBox message={error} /> : <Spinner />}</AuthShell>
  const specialty = options.specialties.find((s) => s.code === form.specialty_code)?.name

  return (
    <AuthShell variant="doctor">
      <h2 className="text-2xl font-semibold text-slate-900">Apply as a Doctor</h2>
      <p className="mt-1 text-sm text-slate-500">Clinical features unlock after you confirm your email and an AIRA administrator approves your credentials.</p>

      <ol className="mt-6 flex gap-2" aria-label="registration steps">
        {STEPS.map((s, i) => (
          <li key={s} className="flex-1" aria-current={i === step ? 'step' : undefined}>
            <div className={clsx('h-1 rounded-full', i <= step ? 'bg-brand-600' : 'bg-slate-200')} />
            <div className={clsx('mt-1.5 text-[11px]', i === step ? 'font-medium text-slate-800' : 'text-slate-400')}>{s}</div>
          </li>
        ))}
      </ol>

      <form onSubmit={next} className="mt-6 space-y-4" noValidate>
        <ErrorBox message={error} />
        {step === 0 && <>
          <Field label="Full name (as on your registration)" id="d-name"><Input id="d-name" value={form.full_name} onChange={set('full_name')} autoComplete="name" /></Field>
          <Field label="Email" id="d-email"><Input id="d-email" type="email" value={form.email} onChange={set('email')} autoComplete="email" /></Field>
          <Field label="Mobile number" id="d-phone"><Input id="d-phone" type="tel" value={form.phone} onChange={set('phone')} autoComplete="tel" placeholder="+91 98765 43210" /></Field>
          <Field label="Password" id="d-pw" hint="At least 8 characters."><Input id="d-pw" type="password" value={form.password} onChange={set('password')} autoComplete="new-password" /></Field>
          <Field label="Confirm password" id="d-pw2"><Input id="d-pw2" type="password" value={form.confirm} onChange={set('confirm')} autoComplete="new-password" /></Field>
        </>}

        {step === 1 && <>
          <Field label="Medical registration number" id="d-reg"><Input id="d-reg" value={form.registration_number} onChange={set('registration_number')} placeholder="e.g. MMC/2015/12345" /></Field>
          <Field label="Medical council" id="d-council">
            <Select id="d-council" value={form.medical_council} onChange={set('medical_council')}>
              <option value="">Select…</option>
              {options.medical_councils.map((c) => <option key={c} value={c}>{c}</option>)}
              <option value={OTHER}>Other (type it)</option>
            </Select>
          </Field>
          {form.medical_council === OTHER && (
            <Field label="Council name" id="d-council-other"><Input id="d-council-other" value={form.council_other} onChange={set('council_other')} /></Field>
          )}
          <Field label="Qualifications" id="d-qual"><Input id="d-qual" value={form.qualifications} onChange={set('qualifications')} placeholder="e.g. MBBS, MD (General Medicine)" /></Field>
          <div className="grid grid-cols-3 gap-3">
            <div className="col-span-2">
              <Field label="Specialisation" id="d-spec">
                <Select id="d-spec" value={form.specialty_code} onChange={set('specialty_code')}>
                  <option value="">Select…</option>
                  {options.specialties.map((s) => <option key={s.code} value={s.code}>{s.name}</option>)}
                </Select>
              </Field>
            </div>
            <Field label="Experience (yrs)" id="d-years"><Input id="d-years" type="number" min={0} max={70} value={form.years_experience} onChange={set('years_experience')} /></Field>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Hospital / clinic (optional)" id="d-hosp"><Input id="d-hosp" value={form.hospital} onChange={set('hospital')} /></Field>
            <Field label="City (optional)" id="d-city"><Input id="d-city" value={form.city} onChange={set('city')} /></Field>
          </div>
        </>}

        {step === 2 && <>
          <p className="text-sm text-slate-600">Upload your <strong>medical registration certificate</strong> (required). A degree certificate and photo ID help the administrator review your application faster.</p>
          <DocumentPicker options={options} value={docs} onChange={setDocs} />
        </>}

        {step === 3 && <>
          <dl className="divide-y divide-slate-100 rounded-2xl bg-slate-50 text-sm">
            {[
              ['Name', form.full_name], ['Email', form.email], ['Mobile', form.phone],
              ['Registration no.', form.registration_number.trim().toUpperCase()], ['Council', council], ['Qualifications', form.qualifications],
              ['Specialisation', specialty ?? ''], ['Experience', `${form.years_experience} years`],
              ['Practice', [form.hospital, form.city].filter(Boolean).join(', ') || '·'],
              ['Documents', docs.map((d) => d.file.name).join(', ')],
            ].map(([k, v]) => (
              <div key={k} className="flex gap-4 px-4 py-2"><dt className="w-32 shrink-0 text-slate-500">{k}</dt><dd className={clsx('min-w-0 break-words text-slate-800', (k === 'Email' || k === 'Registration no.' || k === 'Documents') && 'keep-case')}>{v}</dd></div>
            ))}
          </dl>
          <label className="flex gap-3 text-sm text-slate-700">
            <input type="checkbox" className="mt-0.5 h-4 w-4 accent-brand-600" checked={declaration} onChange={(e) => setDeclaration(e.target.checked)} />
            <span>I confirm that these details and documents are genuine and belong to me. I understand AIRA administrators will review them, and that AIRA is an academic prototype, not a medical device.</span>
          </label>
        </>}

        <div className="flex gap-3 pt-2">
          {step > 0 && <Button type="button" variant="secondary" onClick={() => { setError(null); setStep(step - 1) }}>Back</Button>}
          <Button type="submit" loading={loading} className="flex-1">
            {step < STEPS.length - 1 ? 'Continue' : <><Check className="h-4 w-4" /> Submit Application</>}
          </Button>
        </div>
      </form>
      <p className="mt-6 text-center text-sm text-slate-500">
        Already applied? <Link to="/for-doctors/login" className="font-medium text-brand-700 hover:underline">Doctor sign in</Link>
      </p>
    </AuthShell>
  )
}
