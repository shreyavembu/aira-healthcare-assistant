import type { RiskLevel } from './types'

export const formatDate = (iso: string | null | undefined, withTime = false) => {
  if (!iso) return '·'
  const d = new Date(iso)
  return d.toLocaleString(undefined, withTime
    ? { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }
    : { day: 'numeric', month: 'short', year: 'numeric' })
}

export const formatTime = (iso: string) => new Date(iso).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })

export const relativeTime = (iso: string) => {
  const diff = (Date.now() - new Date(iso).getTime()) / 1000
  if (diff < 60) return 'just now'
  if (diff < 3600) return `${Math.floor(diff / 60)} min ago`
  if (diff < 86400) return `${Math.floor(diff / 3600)} h ago`
  if (diff < 86400 * 7) return `${Math.floor(diff / 86400)} d ago`
  return formatDate(iso)
}

export const RISK: Record<RiskLevel, { label: string; badge: string; dot: string; panel: string; description: string }> = {
  unknown: { label: 'Not assessed', badge: 'bg-slate-100 text-slate-600 ring-slate-200', dot: 'bg-slate-400', panel: 'border-slate-200 bg-slate-50', description: 'AIRA has not assessed risk yet.' },
  low: { label: 'Low risk', badge: 'bg-emerald-50 text-emerald-700 ring-emerald-200', dot: 'bg-emerald-500', panel: 'border-emerald-200 bg-emerald-50', description: 'Likely manageable with self-care. Monitor your symptoms.' },
  moderate: { label: 'Moderate', badge: 'bg-amber-50 text-amber-700 ring-amber-200', dot: 'bg-amber-500', panel: 'border-amber-200 bg-amber-50', description: 'Consider seeing a doctor in the next few days.' },
  high: { label: 'High, see a doctor', badge: 'bg-orange-50 text-orange-700 ring-orange-200', dot: 'bg-orange-500', panel: 'border-orange-300 bg-orange-50', description: 'Please see a doctor promptly (today if possible).' },
  emergency: { label: 'Emergency', badge: 'bg-red-600 text-white ring-red-600', dot: 'bg-red-600', panel: 'border-red-400 bg-red-50', description: 'Seek emergency medical care now.' },
}

export const LANGUAGES: { code: string; name: string }[] = [
  { code: 'en', name: 'English' },
  { code: 'hi', name: 'हिन्दी (Hindi)' },
  { code: 'ta', name: 'தமிழ் (Tamil)' },
  { code: 'te', name: 'తెలుగు (Telugu)' },
  { code: 'kn', name: 'ಕನ್ನಡ (Kannada)' },
  { code: 'ml', name: 'മലയാളം (Malayalam)' },
  { code: 'bn', name: 'বাংলা (Bengali)' },
  { code: 'mr', name: 'मराठी (Marathi)' },
  { code: 'es', name: 'Español' },
  { code: 'fr', name: 'Français' },
  { code: 'de', name: 'Deutsch' },
  { code: 'ar', name: 'العربية' },
  { code: 'zh', name: '中文' },
]

export const languageName = (code: string) => LANGUAGES.find((l) => l.code === code)?.name ?? code.toUpperCase()

export const cap = (s: string | null | undefined) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : '')

/** A doctor's display name, always with a correctly written "Dr." ("dr raj", "DR. Raj" and "Raj" all become "Dr. Raj"). */
export const doctorName = (name: string | null | undefined) => {
  const rest = (name ?? '').trim().replace(/^dr\.?\s+/i, '')
  return rest ? `Dr. ${rest}` : 'Doctor'
}

/** Name to show for a signed-in user: doctors always get the "Dr." prefix. */
export const displayName = (user: { full_name: string; role: string } | null | undefined) =>
  !user ? '' : user.role === 'doctor' ? doctorName(user.full_name) : user.full_name

export const ROLE_LABEL: Record<string, string> = { patient: 'Patient', doctor: 'Doctor', admin: 'Administrator' }

/** Local calendar date (YYYY-MM-DD) of an ISO time, in the viewer's own time zone. */
export const localDay = (iso: string | Date) => {
  const d = typeof iso === 'string' ? new Date(iso) : iso
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
export const formatDay = (iso: string | Date) =>
  (typeof iso === 'string' ? new Date(iso) : iso).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })
export const formatLongDay = (iso: string | Date) =>
  (typeof iso === 'string' ? new Date(iso) : iso).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
/** ISO time with the browser's own offset, from a local date (YYYY-MM-DD) and time (HH:MM). */
export const localIso = (date: string, time: string) => new Date(`${date}T${time}:00`).toISOString()
