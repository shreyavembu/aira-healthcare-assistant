import clsx from 'clsx'
import { Loader2, Mic, Square } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'

interface Props {
  language: string // 'auto' or ISO code
  disabled?: boolean
  onTranscript: (text: string, language: string) => void
  onError: (msg: string) => void
}

const MAX_SECONDS = 60

/** Microphone -> MediaRecorder -> backend Whisper speech-to-text. */
export default function VoiceRecorder({ language, disabled, onTranscript, onError }: Props) {
  const [state, setState] = useState<'idle' | 'recording' | 'transcribing'>('idle')
  const [seconds, setSeconds] = useState(0)
  const recorder = useRef<MediaRecorder | null>(null)
  const chunks = useRef<Blob[]>([])
  const timer = useRef<number | null>(null)

  useEffect(() => () => {
    if (timer.current) window.clearInterval(timer.current)
    recorder.current?.stream.getTracks().forEach((t) => t.stop())
  }, [])

  const supported = typeof window !== 'undefined' && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== 'undefined'

  const start = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const mime = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg'].find((m) => MediaRecorder.isTypeSupported(m))
      const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined)
      chunks.current = []
      rec.ondataavailable = (e) => e.data.size && chunks.current.push(e.data)
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop())
        if (timer.current) window.clearInterval(timer.current)
        const type = rec.mimeType || 'audio/webm'
        const blob = new Blob(chunks.current, { type })
        if (blob.size < 1000) { setState('idle'); return onError('Recording was too short.') }
        setState('transcribing')
        const form = new FormData()
        form.append('audio', blob, `recording.${type.includes('mp4') ? 'mp4' : type.includes('ogg') ? 'ogg' : 'webm'}`)
        if (language !== 'auto') form.append('language', language)
        try {
          const res = await api.upload<{ text: string; language: string }>('/voice/transcribe', form)
          onTranscript(res.text, res.language)
        } catch (e) {
          onError((e as Error).message)
        } finally {
          setState('idle')
        }
      }
      recorder.current = rec
      rec.start()
      setSeconds(0)
      setState('recording')
      timer.current = window.setInterval(() => setSeconds((s) => {
        if (s + 1 >= MAX_SECONDS) rec.state === 'recording' && rec.stop()
        return s + 1
      }), 1000)
    } catch {
      onError('Microphone access was denied or is unavailable. You can still type your message.')
    }
  }

  const stop = () => recorder.current?.state === 'recording' && recorder.current.stop()

  if (!supported) return null
  return (
    <div className="flex items-center gap-2">
      {state === 'recording' && <span className="text-xs font-medium tabular-nums text-red-600" aria-live="polite">● {seconds}s</span>}
      {state === 'transcribing' && <span className="text-xs text-slate-500">Transcribing…</span>}
      <button
        type="button"
        onClick={state === 'recording' ? stop : start}
        disabled={disabled || state === 'transcribing'}
        className={clsx(
          'flex h-10 w-10 items-center justify-center rounded-full transition-colors disabled:opacity-50',
          state === 'recording' ? 'recording bg-red-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-brand-50 hover:text-brand-700',
        )}
        aria-label={state === 'recording' ? 'Stop recording' : 'Speak your message'}
        title={state === 'recording' ? 'Stop recording' : 'Speak (voice input)'}
      >
        {state === 'transcribing' ? <Loader2 className="h-5 w-5 animate-spin" /> : state === 'recording' ? <Square className="h-4 w-4 fill-current" /> : <Mic className="h-5 w-5" />}
      </button>
    </div>
  )
}
