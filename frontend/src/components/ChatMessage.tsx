import clsx from 'clsx'
import { ChevronDown } from 'lucide-react'
import { useState } from 'react'
import { formatTime } from '../lib/format'
import type { Message } from '../lib/types'

function speak(text: string, lang: string, onEnd: () => void) {
  const u = new SpeechSynthesisUtterance(text)
  u.lang = lang
  u.rate = 0.95
  u.onend = onEnd
  u.onerror = onEnd
  window.speechSynthesis.cancel()
  window.speechSynthesis.speak(u)
}

export default function ChatMessage({ m, onQuickReply }: { m: Message; onQuickReply?: (q: string) => void }) {
  const [showSources, setShowSources] = useState(false)
  const [speaking, setSpeaking] = useState(false)

  if (m.role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] sm:max-w-[75%]">
          <div className="rounded-2xl rounded-br-md bg-brand-100 px-4 py-2.5 text-[15px] leading-relaxed text-brand-900 whitespace-pre-wrap">{m.content}</div>
          <div className="mt-1 flex items-center justify-end gap-1 text-[11px] text-slate-400">
            {m.input_mode === 'voice' && <>Voice ·</>} {formatTime(m.created_at)}
          </div>
        </div>
      </div>
    )
  }

  const meta = m.meta ?? {}
  const emergency = meta.risk_level === 'emergency'
  const reply = meta.reply ?? m.content
  const followUps = meta.follow_up_questions ?? []
  const added = (meta.history_updates ?? []).filter((u) => u.type !== 'review')
  const reviews = (meta.history_updates ?? []).filter((u) => u.type === 'review')
  const sources = meta.sources ?? []
  const ctx = meta.patient_context_used
  const usedHistory = ctx && (ctx.conditions.length || ctx.medications.length || ctx.allergies.length || ctx.previous_consultations)

  const [banner, ...rest] = emergency && reply.startsWith('⚠️') ? reply.split('\n\n') : [null, reply]
  const body = emergency && banner ? rest.join('\n\n') : reply

  return (
    <div className="flex">
      <div className="min-w-0 max-w-[92%] sm:max-w-[82%]">
        <div className="mb-1 text-xs font-medium text-brand-700">AIRA</div>
        <div className={clsx('rounded-2xl rounded-tl-md border bg-white px-5 py-4', emergency ? 'border-red-300' : 'border-slate-200/80')}>
          {banner && (
            <div className="mb-3 rounded-xl bg-red-700 px-4 py-3 text-sm font-medium text-white" role="alert">
              {banner}
              <a href="tel:112" className="mt-2 block w-fit rounded-xl bg-white px-3 py-1 text-sm font-semibold text-red-800 hover:bg-red-50">Call 112</a>
            </div>
          )}
          {body && <p className="text-[15px] leading-relaxed text-slate-800 whitespace-pre-wrap">{body}</p>}
          {followUps.length > 0 && (
            <div className="mt-3 border-t border-slate-100 pt-3">
              <div className="mb-2 text-xs font-medium text-slate-500">A few questions</div>
              <ol className="space-y-1.5">
                {followUps.map((q, i) => (
                  <li key={i} className="flex gap-2 text-[15px] text-slate-800">
                    <span className="w-4 shrink-0 text-sm text-brand-600">{i + 1}.</span>
                    {onQuickReply ? <button type="button" className="text-left hover:text-brand-700" onClick={() => onQuickReply(q)} title="Quote this question in your reply">{q}</button> : <span>{q}</span>}
                  </li>
                ))}
              </ol>
            </div>
          )}
          {added.length > 0 && (
            <div className="mt-3 rounded-xl bg-brand-50 px-3 py-2 text-xs text-brand-800">
              Added to your health record: {added.map((u) => `${u.name} (${u.type === 'past_medication' ? 'past medication' : u.type})`).join(', ')}
            </div>
          )}
          {reviews.map((u, i) => (
            <div key={i} className="mt-2 rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-900">please check: {u.note}</div>
          ))}
        </div>
        <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-400">
          <span>{formatTime(m.created_at)}</span>
          {usedHistory ? (
            <span className="flex items-center gap-1" title={[...ctx!.conditions, ...ctx!.medications, ...ctx!.allergies].join(', ')}>
              Used your history
            </span>
          ) : null}
          {sources.length > 0 && (
            <button type="button" onClick={() => setShowSources(!showSources)} className="flex items-center gap-1 hover:text-brand-700">
              {sources.length} knowledge sources <ChevronDown className={clsx('h-3 w-3 transition-transform', showSources && 'rotate-180')} />
            </button>
          )}
          {'speechSynthesis' in window && (
            <button type="button" className="flex items-center gap-1 hover:text-brand-700"
              onClick={() => { if (speaking) { window.speechSynthesis.cancel(); setSpeaking(false) } else { setSpeaking(true); speak(m.content.replace('⚠️', ''), m.language, () => setSpeaking(false)) } }}>
              {speaking ? 'Stop' : 'Read aloud'}
            </button>
          )}
          {meta.ai_available === false && <span className="text-amber-700">AI engine offline, safety rules only</span>}
        </div>
        {showSources && (
          <ul className="mt-2 space-y-1 rounded-xl bg-slate-100/70 p-3 text-xs text-slate-600">
            {sources.map((s) => (
              <li key={s.n}>
                <span className="font-mono text-slate-400">[{s.n}]</span> {s.title} · {s.section}
                {s.source_url && <> · <a className="text-brand-700 hover:underline" href={s.source_url} target="_blank" rel="noreferrer">{s.source_name ?? 'source'}</a></>}
                <span className="text-slate-400"> (relevance {s.score.toFixed(2)}{s.cited ? ', cited' : ''})</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
