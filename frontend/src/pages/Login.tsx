import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import AuthShell from '../components/AuthShell'
import Disclaimer from '../components/Disclaimer'
import { Button, ErrorBox, Field, Input } from '../components/ui'
import { PORTAL_LOGIN } from '../lib/access'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import type { Portal } from '../lib/types'

const DEMO: Record<Portal, { label: string; email: string }[]> = {
  patient: [
    { label: 'Patient with history', email: 'priya@aira.demo' },
    { label: 'New patient', email: 'arjun@aira.demo' },
  ],
  doctor: [
    { label: 'Approved doctor', email: 'doctor@aira.demo' },
    { label: 'Pending applicant', email: 'dr.ravi@aira.demo' },
  ],
  admin: [{ label: 'Administrator', email: 'admin@aira.demo' }],
}

const COPY: Record<Portal, { title: string; subtitle: string }> = {
  patient: { title: 'Welcome Back', subtitle: 'Sign in to your patient account.' },
  doctor: { title: 'Doctor Sign In', subtitle: 'Sign in to AIRA for Doctors.' },
  admin: { title: 'Administrator Sign In', subtitle: 'Restricted to AIRA administrators.' },
}

export default function Login({ portal = 'patient' }: { portal?: Portal }) {
  const { login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [otherPortal, setOtherPortal] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setOtherPortal(null)
    setLoading(true)
    try {
      await login(email, password, portal)
      const from = (location.state as { from?: { pathname: string } } | null)?.from?.pathname
      navigate(from || '/', { replace: true })
    } catch (err) {
      if (err instanceof ApiError && err.code === 'email_not_verified') {
        navigate('/verify-email', { state: { email: (err.data?.email as string) || email, message: err.message, sent: Boolean(err.data?.email_sent) } })
        return
      }
      if (err instanceof ApiError && err.code === 'wrong_portal') setOtherPortal(PORTAL_LOGIN[String(err.data?.role)] ?? null)
      setError((err as Error).message)
    } finally {
      setLoading(false)
    }
  }

  const c = COPY[portal]
  return (
    <AuthShell variant={portal}>
      <h2 className="text-2xl font-semibold text-slate-900">{c.title}</h2>
      <p className="mt-1 text-sm text-slate-500">{c.subtitle}</p>
      <form onSubmit={submit} className="mt-8 space-y-4" aria-label={`${portal} sign in`}>
        <ErrorBox message={error} />
        {otherPortal && (
          <Link to={otherPortal} className="block text-sm font-medium text-brand-700 hover:underline">Go to the right sign-in page</Link>
        )}
        <Field label="Email" id="email">
          <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Password" id="password">
          <Input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button type="submit" loading={loading} className="w-full">Sign In</Button>
      </form>

      <div className="mt-6 space-y-2 text-center text-sm text-slate-500">
        {portal === 'patient' && <>
          <p>New here? <Link to="/register" className="font-medium text-brand-700 hover:underline">Create a patient account</Link></p>
          <p>Are you a doctor? <Link to="/for-doctors/login" className="font-medium text-brand-700 hover:underline">Doctor sign in</Link></p>
        </>}
        {portal === 'doctor' && <>
          <p>Not registered yet? <Link to="/for-doctors/register" className="font-medium text-brand-700 hover:underline">Apply as a doctor</Link></p>
          <p>Looking for patient sign in? <Link to="/login" className="font-medium text-brand-700 hover:underline">Go here</Link></p>
        </>}
        {portal === 'admin' && <p><Link to="/welcome" className="font-medium text-brand-700 hover:underline">Back to AIRA</Link></p>}
      </div>

      <div className="mt-10 rounded-2xl bg-slate-100/70 p-4">
        <div className="text-xs text-slate-500">Demo accounts · password <code>demo1234</code></div>
        <div className="mt-2 grid grid-cols-2 gap-2">
          {DEMO[portal].map((d) => (
            <button key={d.email} type="button" onClick={() => { setEmail(d.email); setPassword('demo1234') }}
              className="rounded-xl bg-white px-3 py-2 text-left text-xs hover:bg-brand-50">
              <div className="font-medium text-slate-800">{d.label}</div>
              <div className="truncate text-slate-500">{d.email}</div>
            </button>
          ))}
        </div>
      </div>
      <Disclaimer compact className="mt-6" />
    </AuthShell>
  )
}
