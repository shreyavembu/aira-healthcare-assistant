import clsx from 'clsx'
import { Send, Siren } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import AssessmentCard from '../components/AssessmentCard'
import ChatMessage from '../components/ChatMessage'
import DoctorRecommendation from '../components/DoctorRecommendation'
import Disclaimer from '../components/Disclaimer'
import PipelineProgress from '../components/PipelineProgress'
import { Badge, Button, ErrorBox, RiskBadge, Select, Spinner } from '../components/ui'
import VoiceRecorder from '../components/VoiceRecorder'
import { api, streamTurn } from '../lib/api'
import { LANGUAGES, RISK, cap } from '../lib/format'
import type { Assessment, ConsultationDetail, History, Message, Recommendation, Symptom } from '../lib/types'

const STARTERS = [
  'I have a cold.',
  "I've had a fever for three days.",
  'I have asthma and now I have a cough.',
  'What are the warning signs of dengue?',
]

export default function Consultation() {
  const { id } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const askedRef = useRef(false)
  const [consultation, setConsultation] = useState<ConsultationDetail | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [symptoms, setSymptoms] = useState<Symptom[]>([])
  const [assessment, setAssessment] = useState<Assessment | null>(null)
  const [recommendation, setRecommendation] = useState<Recommendation | undefined>(undefined)
  const [reopening, setReopening] = useState(false)
  const [history, setHistory] = useState<History | null>(null)
  const [loading, setLoading] = useState(id !== 'new')
  const [stages, setStages] = useState<string[] | null>(null)
  const [input, setInput] = useState('')
  const [voiceLang, setVoiceLang] = useState('auto')
  const [pendingMode, setPendingMode] = useState<'text' | 'voice'>('text')
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<'chat' | 'insights'>('chat')
  const [completing, setCompleting] = useState(false)
  const createdId = useRef<number | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    api.get<History>('/history').then(setHistory).catch(() => {})
  }, [])

  useEffect(() => {
    if (id === 'new') {
      setConsultation(null); setMessages([]); setSymptoms([]); setAssessment(null); setRecommendation(undefined); setLoading(false)
      return
    }
    if (createdId.current !== null && String(createdId.current) === id) return // just created during this session
    setLoading(true)
    api.get<ConsultationDetail>(`/consultations/${id}`)
      .then((c) => {
        setConsultation(c); setMessages(c.messages); setSymptoms(c.symptoms); setAssessment(c.assessments.at(-1) ?? null)
        setRecommendation(c.recommendation)
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [id, navigate])

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, stages])

  const send = useCallback(async (text: string, mode: 'text' | 'voice' = 'text') => {
    const content = text.trim()
    if (!content || stages) return
    setError(null)
    let c = consultation
    try {
      if (!c) {
        c = await api.post<ConsultationDetail>('/consultations', {})
        createdId.current = c.id
        setConsultation(c)
        navigate(`/consult/${c.id}`, { replace: true })
      }
    } catch (e) {
      return setError((e as Error).message)
    }
    const temp: Message = { id: -Date.now(), role: 'user', content, language: '', input_mode: mode, meta: null, created_at: new Date().toISOString() }
    setMessages((m) => [...m, temp])
    setInput('')
    setPendingMode('text')
    setStages([])
    try {
      await streamTurn(`/consultations/${c.id}/messages/stream`, { content, input_mode: mode }, (ev) => {
        if (ev.type === 'stage') setStages((s) => [...(s ?? []), ev.stage])
        else if (ev.type === 'error') setError(`AIRA could not complete this turn: ${ev.detail}`)
        else if (ev.type === 'result') {
          const r = ev.data
          setMessages((m) => [...m.filter((x) => x.id !== temp.id), r.user_message, r.assistant_message])
          setSymptoms(r.symptoms)
          if (r.assessment) setAssessment(r.assessment)
          if (r.recommendation) setRecommendation(r.recommendation)
          setConsultation((prev) => (prev ? { ...prev, ...r.consultation } : prev))
          if (r.history_updates.length) api.get<History>('/history').then(setHistory).catch(() => {})
        }
      })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setStages(null)
      inputRef.current?.focus()
    }
  }, [consultation, navigate, stages])

  // started from another page with a question (e.g. "ask aira" on a report): send it once
  useEffect(() => {
    const ask = (location.state as { ask?: string } | null)?.ask
    if (id === 'new' && ask && !askedRef.current && !loading) { askedRef.current = true; send(ask) }
  }, [id, location.state, loading, send])

  const onSubmit = (e: FormEvent) => { e.preventDefault(); send(input, pendingMode) }
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(input, pendingMode) }
  }

  const complete = async () => {
    if (!consultation) return
    setCompleting(true)
    try {
      await api.post(`/consultations/${consultation.id}/complete`)
      navigate(`/consultations/${consultation.id}`)
    } catch (e) {
      setError((e as Error).message)
      setCompleting(false)
    }
  }

  const reopen = async () => {
    if (!consultation) return
    setReopening(true)
    try {
      const c = await api.post<ConsultationDetail>(`/consultations/${consultation.id}/reopen`)
      setConsultation(c)
      inputRef.current?.focus()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setReopening(false)
    }
  }

  if (loading) return <Spinner label="Loading consultation…" />
  const completed = consultation?.status === 'completed'
  const lastMeta = [...messages].reverse().find((m) => m.role === 'assistant')?.meta
  const ctxUsed = lastMeta?.patient_context_used
  const risk = consultation?.risk_level ?? 'unknown'
  const busy = stages !== null || completed

  const insights = (
    <div className="space-y-7 p-6">
      <section>
        <h3 className="mb-2 text-sm font-medium text-slate-900">Current risk</h3>
        <div className={clsx('rounded-xl border p-3', RISK[risk].panel)}>
          <RiskBadge level={risk} />
          <p className="mt-1.5 text-sm text-slate-700">{RISK[risk].description}</p>
        </div>
      </section>
      <section>
        <h3 className="mb-2 text-sm font-medium text-slate-900">Symptoms captured</h3>
        {symptoms.length === 0 ? <p className="text-sm text-slate-400">AIRA will list symptoms here as you describe them.</p> : (
          <ul className="space-y-2">
            {symptoms.map((s) => (
              <li key={s.id} className="rounded-xl bg-slate-50 px-3 py-2">
                <div className="text-sm font-medium text-slate-900">{cap(s.name)}</div>
                <div className="mt-0.5 flex flex-wrap gap-1.5 text-xs text-slate-500">
                  {s.duration && <Badge>{s.duration}</Badge>}
                  {s.severity && <Badge tone="amber">{s.severity}</Badge>}
                  {s.onset && <Badge tone="blue">{s.onset}</Badge>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section>
        <h3 className="mb-2 text-sm font-medium text-slate-900">Your history in context</h3>
        {history && (history.conditions.length + history.medications.length + history.allergies.length) > 0 ? (
          <div className="flex flex-wrap gap-1.5">
            {history.conditions.filter((c) => c.status !== 'resolved' && !c.duplicate_of).map((c) => <Badge key={`c${c.id}`} tone="violet">{c.name}</Badge>)}
            {history.medications.filter((m) => m.active && !m.duplicate_of).map((m) => <Badge key={`m${m.id}`} tone="blue">{m.name}</Badge>)}
            {history.allergies.filter((a) => !a.duplicate_of).map((a) => <Badge key={`a${a.id}`} tone="amber">Allergy: {a.substance}</Badge>)}
          </div>
        ) : <p className="text-sm text-slate-400">No history stored yet. AIRA may ask about relevant conditions and medicines.</p>}
      </section>
      <section>
        <h3 className="mb-2 text-sm font-medium text-slate-900">Doctor recommendation</h3>
        <DoctorRecommendation rec={recommendation} compact bookingFor={consultation?.id} />
      </section>
      {ctxUsed && (
        <section>
          <h3 className="mb-2 text-sm font-medium text-slate-900">Context AIRA used (last reply)</h3>
          <ul className="space-y-1 text-xs text-slate-600">
            {(ctxUsed.previous_consultation_list ?? []).map((c) => (
              <li key={c.id}>• Previous consultation {c.date}: <Link className="text-brand-700 hover:underline" to={`/consultations/${c.id}`}>{c.title}</Link></li>
            ))}
            {(ctxUsed.memory_items ?? []).length > 0 && <li>• {ctxUsed.memory_items!.length} older record(s) retrieved by similarity ({[...new Set(ctxUsed.memory_items!.map((m) => m.kind))].join(', ')})</li>}
            {(ctxUsed.reports_considered ?? []).length > 0 && <li>• Reports available: {ctxUsed.reports_considered!.join(', ')}</li>}
            {(ctxUsed.questions_already_answered ?? 0) > 0 && <li>• {ctxUsed.questions_already_answered} earlier question(s) already answered, AIRA won't ask them again</li>}
            {(ctxUsed.earlier_messages_compressed ?? 0) > 0 && <li>• {ctxUsed.earlier_messages_compressed} older message(s) summarised to keep the context short</li>}
            {ctxUsed.is_new_patient && <li>• New patient, no stored history</li>}
          </ul>
          <p className="mt-1 text-[11px] text-slate-400">Earlier AI assessments are treated as possibilities, not diagnoses.</p>
        </section>
      )}
      <section>
        <h3 className="mb-2 text-sm font-medium text-slate-900">Health assessment</h3>
        {assessment ? <AssessmentCard a={assessment} compact /> : <p className="text-sm text-slate-400">After gathering enough information, AIRA will provide an assessment here.</p>}
      </section>
    </div>
  )

  return (
    <div className="flex h-full flex-col">
      {/* header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200/70 bg-slate-50 px-4 py-4 sm:px-8">
        <div className="min-w-0">
          <h1 className="truncate text-[17px] font-semibold text-slate-900">{consultation?.title && consultation.title !== 'New consultation' ? cap(consultation.title) : 'New Consultation'}</h1>
          <p className="text-xs text-slate-500">Conversation with AIRA</p>
        </div>
        <div className="flex items-center gap-2">
          <RiskBadge level={risk} />
          {consultation && messages.length > 0 && !completed && (
            <Button variant="secondary" onClick={complete} loading={completing} disabled={busy}>Finish and View Summary</Button>
          )}
        </div>
      </div>
      {risk === 'emergency' && (
        <div className="flex flex-wrap items-center gap-3 bg-red-700 px-4 py-3 text-sm text-white sm:px-8" role="alert">
          <Siren className="h-5 w-5 shrink-0" />
          <span className="flex-1 font-medium">Possible emergency detected. Call emergency services (112) or go to the nearest emergency department now.</span>
          <a href="tel:112" className="rounded-xl bg-white px-3 py-1 font-semibold text-red-800">Call 112</a>
        </div>
      )}
      {/* mobile tabs */}
      <div className="flex border-b border-slate-200/70 bg-slate-50 xl:hidden">
        {(['chat', 'insights'] as const).map((t) => (
          <button key={t} onClick={() => setTab(t)} className={clsx('flex-1 py-2 text-sm font-medium', tab === t ? 'border-b-2 border-brand-600 text-brand-700' : 'text-slate-500')}>
            {t === 'chat' ? 'Conversation' : 'Assessment & symptoms'}
          </button>
        ))}
      </div>

      <div className="flex min-h-0 flex-1">
        <div className={clsx('flex min-w-0 flex-1 flex-col', tab !== 'chat' && 'hidden xl:flex')}>
          <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
            <div className="mx-auto max-w-3xl space-y-5">
              {messages.length === 0 && !busy && (
                <div className="py-10 text-center">
                  <h2 className="text-2xl font-semibold text-slate-900">What's bothering you today?</h2>
                  <p className="mx-auto mt-2 max-w-md text-sm text-slate-500">Describe your symptoms in your own words, type or tap the microphone. You can write in English or your own language.</p>
                  <div className="mx-auto mt-6 grid max-w-xl gap-2 sm:grid-cols-2">
                    {STARTERS.map((s) => (
                      <button key={s} onClick={() => send(s)} className="rounded-2xl border border-slate-200/80 bg-white px-4 py-3 text-left text-sm text-slate-700 hover:bg-brand-50">{s}</button>
                    ))}
                  </div>
                  <Disclaimer compact className="mx-auto mt-8 max-w-xl text-left" />
                </div>
              )}
              {messages.map((m, i) => {
                const day = new Date(m.created_at).toDateString()
                const newDay = i === 0 || new Date(messages[i - 1].created_at).toDateString() !== day
                return (
                  <div key={m.id} className="space-y-5">
                    {newDay && (
                      <div className="flex items-center gap-3 text-[11px] font-medium text-slate-400" aria-hidden>
                        <span className="h-px flex-1 bg-slate-200" />{new Date(m.created_at).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })}<span className="h-px flex-1 bg-slate-200" />
                      </div>
                    )}
                    <ChatMessage m={m} onQuickReply={(q) => { setInput((v) => (v ? v + '\n' : '') + q.replace(/\?$/, '') + ': '); inputRef.current?.focus() }} />
                  </div>
                )
              })}
              {stages !== null && <PipelineProgress stages={stages} />}
            </div>
          </div>

          <div className="px-4 pb-4 pt-2 sm:px-8">
            {completed && (
              <div className="mx-auto mb-3 flex max-w-3xl flex-wrap items-center justify-between gap-3 rounded-2xl bg-brand-50 px-4 py-3 text-sm text-brand-900">
                <span>This consultation was completed. You can continue it, AIRA will remember everything above.</span>
                <Button onClick={reopen} loading={reopening}>Continue This Conversation</Button>
              </div>
            )}
            <form onSubmit={onSubmit} className="mx-auto max-w-3xl">
              {error && <div className="mb-2"><ErrorBox message={error} /></div>}
              <div className="flex items-end gap-2 rounded-2xl border border-slate-200 bg-white p-2 focus-within:border-brand-400 focus-within:ring-2 focus-within:ring-brand-500/10">
                <textarea
                  ref={inputRef}
                  value={input}
                  onChange={(e) => { setInput(e.target.value); if (!e.target.value) setPendingMode('text') }}
                  onKeyDown={onKey}
                  rows={Math.min(5, Math.max(1, input.split('\n').length))}
                  placeholder={completed ? 'Reopen the consultation to continue…' : busy ? 'AIRA is thinking…' : 'Describe how you feel…'}
                  aria-label="Message to AIRA"
                  className="max-h-40 flex-1 resize-none border-0 bg-transparent px-2 py-2 text-[15px] focus:outline-none"
                  disabled={busy}
                />
                <VoiceRecorder language={voiceLang} disabled={busy}
                  onTranscript={(text) => { setInput((v) => (v ? v + ' ' : '') + text); setPendingMode('voice'); inputRef.current?.focus() }}
                  onError={setError} />
                <button type="submit" disabled={busy || !input.trim()} aria-label="Send"
                  className="flex h-10 w-10 items-center justify-center rounded-full bg-brand-600 text-white hover:bg-brand-700 disabled:opacity-40">
                  <Send className="h-4.5 w-4.5 h-[18px] w-[18px]" />
                </button>
              </div>
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
                <span>{pendingMode === 'voice' ? 'Transcribed from your voice. Check it, then send.' : 'Enter to send · Shift+Enter for a new line'}</span>
                <label className="flex items-center gap-1.5">
                  Voice language
                  <Select value={voiceLang} onChange={(e) => setVoiceLang(e.target.value)} className="!w-auto !py-1 text-xs">
                    <option value="auto">Auto-detect</option>
                    {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
                  </Select>
                </label>
              </div>
            </form>
          </div>
        </div>

        <aside className={clsx('w-full shrink-0 overflow-y-auto border-l border-slate-200/70 bg-white xl:block xl:w-96', tab === 'insights' ? 'block' : 'hidden')}>
          {insights}
          {consultation && <div className="px-6 pb-6"><Link to="/consultations" className="text-xs text-slate-500 hover:text-brand-700">All consultations</Link></div>}
        </aside>
      </div>
    </div>
  )
}
