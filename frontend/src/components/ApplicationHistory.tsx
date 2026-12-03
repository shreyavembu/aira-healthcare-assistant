import { cap, doctorName, formatDate } from '../lib/format'
import type { ApplicationEvent } from '../lib/types'

const ACTIONS: Record<string, string> = {
  submitted: 'Application submitted',
  resubmitted: 'Resubmitted with more information',
  document_added: 'Document added',
  approved: 'Approved',
  rejected: 'Not approved',
  info_requested: 'More information requested',
  suspended: 'Access suspended',
  reinstated: 'Access restored',
}

/** Verification history: who did what, when, and why. */
export default function ApplicationHistory({ events }: { events: ApplicationEvent[] }) {
  return (
    <ol className="relative space-y-4 border-l border-slate-200 pl-5" aria-label="verification history">
      {[...events].reverse().map((e) => (
        <li key={e.id} className="relative">
          <span className="absolute -left-[25px] top-1.5 h-2.5 w-2.5 rounded-full bg-brand-500 ring-4 ring-white" aria-hidden />
          <div className="text-sm font-medium text-slate-800">{ACTIONS[e.action] ?? cap(e.action.replace(/_/g, ' '))}</div>
          <div className="text-xs text-slate-500">
            {formatDate(e.created_at, true)}
            {e.actor ? ` · ${e.actor.role === 'doctor' ? doctorName(e.actor.name) : e.actor.name}${e.actor.role === 'admin' ? ' (administrator)' : ''}${e.actor.email ? ` · ${e.actor.email}` : ''}` : ' · System'}
          </div>
          {e.note && <p className="mt-1 whitespace-pre-wrap rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-700">{e.note}</p>}
        </li>
      ))}
    </ol>
  )
}
