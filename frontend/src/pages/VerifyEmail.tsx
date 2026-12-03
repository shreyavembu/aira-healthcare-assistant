import { useEffect, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import AuthShell from '../components/AuthShell'
import { Button, ErrorBox, Field, Input } from '../components/ui'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'

interface VerifyState { email?: string; message?: string; sent?: boolean }

const RESEND_SECONDS = 60

/** Step after registration (or after signing in to an unconfirmed account): enter the 6-digit code sent by email. */
export default function VerifyEmail() {
  const { verifyEmail, resendVerification } = useAuth()
  const navigate = useNavigate()
  const state = (useLocation().state as VerifyState | null) ?? {}
  const [email, setEmail] = useState(state.email ?? '')
  const [code, setCode] = useState('')
  const [info, setInfo] = useState<string | null>(state.message ?? null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [wait, setWait] = useState(state.sent ? RESEND_SECONDS : 0)

  useEffect(() => {
    if (wait <= 0) return
    const t = setTimeout(() => setWait((w) => w - 1), 1000)
    return () => clearTimeout(t)
  }, [wait])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      await verifyEmail(email, code)
      navigate('/', { replace: true })
    } catch (err) {
      if (err instanceof ApiError && err.code === 'already_verified') {
        navigate('/login', { replace: true })
        return
      }
      setError((err as Error).message)
      setCode('')
    } finally {
      setLoading(false)
    }
  }

  const resend = async () => {
    setError(null)
    try {
      await resendVerification(email)
      setInfo(`If ${email} has an account waiting for verification, a new code is on its way.`)
      setWait(RESEND_SECONDS)
    } catch (err) {
      const retry = err instanceof ApiError ? Number(err.data?.retry_after) : NaN
      if (Number.isFinite(retry) && retry > 0 && retry < 3600) setWait(retry)
      setError((err as Error).message)
    }
  }

  return (
    <AuthShell>
      <h2 className="text-2xl font-semibold text-slate-900">Check Your Email</h2>
      <p className="mt-1 text-sm text-slate-500">Enter the 6-digit code we sent to confirm your email address. It expires after 10 minutes.</p>
      <form onSubmit={submit} className="mt-8 space-y-4">
        {info && <div role="status" className="rounded-2xl bg-brand-50 px-4 py-3 text-sm text-brand-800">{info}</div>}
        <ErrorBox message={error} />
        <Field label="Email" id="v-email">
          <Input id="v-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Verification code" id="v-code">
          <Input id="v-code" inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required
            className="text-center font-mono text-lg tracking-[0.5em]" value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} />
        </Field>
        <Button type="submit" loading={loading} disabled={code.length !== 6 || !email} className="w-full">Verify and Continue</Button>
      </form>
      <div className="mt-6 flex items-center justify-between text-sm text-slate-500">
        <button type="button" onClick={resend} disabled={wait > 0 || !email}
          className="font-medium text-brand-700 hover:underline disabled:cursor-not-allowed disabled:text-slate-400 disabled:no-underline">
          {wait > 0 ? `Resend code in ${wait}s` : 'Resend code'}
        </button>
        <Link to="/login" className="hover:underline">Back to sign in</Link>
      </div>
    </AuthShell>
  )
}
