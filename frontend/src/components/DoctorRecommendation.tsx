import clsx from 'clsx'
import { CalendarPlus } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { DirectoryDoctor, Recommendation, Urgency } from '../lib/types'
import { doctorName } from '../lib/format'

const URGENCY: Record<Urgency, { label: string; cls: string }> = {
  routine: { label: 'Routine appointment', cls: 'bg-brand-50 text-brand-800 border-brand-100' },
  soon: { label: 'See a doctor within a few days', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  urgent: { label: 'See a doctor today', cls: 'bg-orange-50 text-orange-800 border-orange-300' },
  emergency: { label: 'Emergency, do not book an appointment', cls: 'bg-red-700 text-white border-red-700' },
}

export function VerificationBadge({ status }: { status: DirectoryDoctor['verification_status'] }) {
  if (status === 'verified')
    return <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-1.5 py-0.5 text-[11px] font-semibold text-emerald-700">Verified listing</span>
  if (status === 'demo')
    return <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-1.5 py-0.5 text-[11px] font-semibold text-amber-800">Demo · fictional, not a real doctor</span>
  return <span className="rounded-full bg-slate-100 px-1.5 py-0.5 text-[11px] font-semibold text-slate-600">Unverified</span>
}

export function DoctorCard({ d }: { d: DirectoryDoctor }) {
  return (
    <li className={clsx('rounded-xl border p-3.5', d.verification_status === 'demo' ? 'border-dashed border-amber-300 bg-amber-50/50' : 'border-slate-200/80')}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="text-sm font-semibold text-slate-900">{doctorName(d.full_name)}</div>
          <div className="text-xs text-slate-600">{d.specialty}{d.qualifications ? ` · ${d.qualifications}` : ''}</div>
        </div>
        <VerificationBadge status={d.verification_status} />
      </div>
      <ul className="mt-2 space-y-0.5 text-xs text-slate-600">
        {d.hospital && <li className="flex items-center gap-1.5">{d.hospital}</li>}
        {(d.address || d.city) && <li className="flex items-center gap-1.5">{[d.address, d.city, d.state].filter(Boolean).join(', ')}</li>}
        {d.phone && <li className="flex items-center gap-1.5"><a className="text-brand-700 hover:underline" href={`tel:${d.phone}`}>{d.phone}</a></li>}
        {d.email && <li className="flex items-center gap-1.5">{d.email}</li>}
        {d.consultation_info && <li className="pt-1 text-slate-500">{d.consultation_info}</li>}
        {d.verification_status === 'verified' && d.verification_source && (
          <li className="pt-1 text-[11px] text-emerald-700">Verified{d.verified_at ? ` on ${new Date(d.verified_at).toLocaleDateString()}` : ''} via: {d.verification_source}</li>
        )}
      </ul>
    </li>
  )
}

/** AIRA's doctor recommendation: suggested SPECIALTY (AI-assisted) + listings from the verified directory. */
export default function DoctorRecommendation({ rec, compact, bookingFor }: { rec: Recommendation | undefined; compact?: boolean; bookingFor?: number }) {
  if (!rec?.needed) return <p className="text-sm text-slate-400">No doctor visit suggested so far. AIRA will suggest one if your symptoms need professional attention.</p>
  const u = URGENCY[rec.urgency ?? 'routine']

  if (rec.urgency === 'emergency') {
    return (
      <div className="space-y-2">
        <div className={clsx('flex items-start gap-2 rounded-xl border p-3 text-sm', u.cls)} role="alert">
          
          <div><div className="font-semibold">{u.label}</div><p className="mt-0.5">Call emergency services (112) or go to the nearest emergency department now.</p></div>
        </div>
        <a href="tel:112" className="block w-full rounded-xl bg-red-700 py-2 text-center text-sm font-semibold text-white hover:bg-red-800">Call 112</a>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      <div className={clsx('rounded-xl border px-3 py-2 text-sm font-medium', u.cls)}>{u.label}</div>
      {rec.specialty && (
        <div className="rounded-xl bg-slate-50 p-3.5">
          <div className="text-xs text-slate-500">Suggested type of doctor</div>
          <div className="mt-1 font-semibold text-slate-900">{rec.specialty.name}</div>
          {!compact && rec.basis?.matched && rec.basis.matched.length > 0 && (
            <div className="mt-1 text-xs text-slate-500">Based on: {rec.basis.matched.join(', ')}</div>
          )}
          <p className="mt-1.5 text-[11px] text-slate-500">{rec.disclaimer}</p>
        </div>
      )}
      {bookingFor && (
        <Link to={`/appointments/book?consultation=${bookingFor}${rec.specialty ? `&specialty=${rec.specialty.code}` : ''}`}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand-700 px-4 py-2 text-sm font-medium text-white hover:bg-brand-800">
          <CalendarPlus className="h-4 w-4" aria-hidden /> Book Appointment
        </Link>
      )}
      <div>
        <div className="mb-1.5 text-xs font-semibold text-slate-500">From AIRA's doctor directory</div>
        {rec.directory_note && <p className="mb-2 rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-600">{rec.directory_note}</p>}
        {rec.doctors && rec.doctors.length > 0 ? (
          <ul className="space-y-2">{rec.doctors.map((d) => <DoctorCard key={d.id} d={d} />)}</ul>
        ) : !rec.directory_note && <p className="text-xs text-slate-400">No listings found.</p>}
      </div>
    </div>
  )
}
