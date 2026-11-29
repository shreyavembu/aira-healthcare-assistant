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
