import { Check, Loader2 } from 'lucide-react'

const ORDER = [
  ['received', 'Message received'],
  ['translating', 'Understanding your language'],
  ['safety_precheck', 'Checking for warning signs'],
  ['patient_context', 'Retrieving your health history'],
  ['knowledge', 'Searching medical knowledge base'],
  ['reasoning', 'AIRA is thinking'],
  ['safety_review', 'Safety review'],
  ['saving', 'Updating your records'],
] as const

/** Live view of the AIRA pipeline stages streamed from the backend. */
export default function PipelineProgress({ stages }: { stages: string[] }) {
  const current = stages[stages.length - 1]
  return (
    <div aria-live="polite">
      <div className="mb-1 text-xs font-medium text-brand-700">AIRA</div>
      <div className="w-fit rounded-2xl rounded-tl-md border border-slate-200/80 bg-white px-5 py-4">
        <div className="typing mb-2 flex gap-1 text-brand-600" aria-hidden><span>●</span><span>●</span><span>●</span></div>
        <ul className="space-y-1">
          {ORDER.map(([key, label]) => {
            const done = stages.includes(key) && key !== current
            const active = key === current
            if (key === 'translating' && !stages.includes(key)) return null
            if (!done && !active) return <li key={key} className="flex items-center gap-2 text-xs text-slate-300"><span className="h-3.5 w-3.5 rounded-full border border-slate-200" />{label}</li>
            return (
              <li key={key} className={`flex items-center gap-2 text-xs ${active ? 'font-medium text-slate-800' : 'text-slate-500'}`}>
                {active ? <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-600" /> : <Check className="h-3.5 w-3.5 text-brand-500" />}
                {label}{active && key === 'reasoning' && <span className="font-normal text-slate-400"> · a local model, this can take up to a minute</span>}
              </li>
            )
          })}
        </ul>
      </div>
    </div>
  )
}
