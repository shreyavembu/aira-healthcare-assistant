import type { User } from './types'

/** Mirrors the backend rule (auth/deps.py ensure_clinical_access). The backend enforces it; this only shapes the UI. */
export const hasClinicalAccess = (u: User | null) => !!u && (u.role === 'admin' || (u.role === 'doctor' && u.doctor_status === 'approved'))

export const DOCTOR_STATUS: Record<string, { label: string; tone: 'amber' | 'brand' | 'slate' | 'blue' | 'violet'; text: string }> = {
  pending: { label: 'under review', tone: 'amber', text: 'An AIRA administrator is reviewing your registration details and documents.' },
  needs_info: { label: 'more information needed', tone: 'violet', text: 'The administrator has asked for more information. Add it below and resubmit.' },
  approved: { label: 'approved', tone: 'brand', text: 'Your credentials were reviewed and approved. Clinical features are available.' },
  rejected: { label: 'not approved', tone: 'slate', text: 'Your application was not approved. Clinical features are not available.' },
  suspended: { label: 'suspended', tone: 'slate', text: 'Your access to clinical features has been suspended by an administrator.' },
  not_submitted: { label: 'no application', tone: 'slate', text: 'This doctor account has no credential application. Please contact the AIRA administrator.' },
}

export const formatBytes = (n: number) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} kb` : `${(n / 1024 / 1024).toFixed(1)} mb`)

export const PORTAL_LOGIN: Record<string, string> = { patient: '/login', doctor: '/for-doctors/login', admin: '/admin/login' }
