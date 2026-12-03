export type Role = 'patient' | 'doctor' | 'admin'
export type RiskLevel = 'unknown' | 'low' | 'moderate' | 'high' | 'emergency'

export interface User {
  id: number
  email: string
  full_name: string
  role: Role
  is_active: boolean
  email_verified: boolean
  created_at: string
  patient_id: number | null
  /** Doctors only: credential review status. Clinical features need 'approved'. */
  doctor_status: DoctorStatus | null
}

export type DoctorStatus = 'pending' | 'approved' | 'rejected' | 'needs_info' | 'suspended' | 'not_submitted'
export type Portal = 'patient' | 'doctor' | 'admin'

export interface DoctorDocument {
  id: number
  doc_type: string
  doc_type_label: string
  original_filename: string
  content_type: string
  size_bytes: number
  uploaded_at: string
}

export interface ApplicationEvent {
  id: number
  action: string
  from_status: string | null
  to_status: string | null
  note: string | null
  created_at: string
  actor: { name: string; role: string; email?: string } | null
}

export interface DoctorApplication {
  id: number
  status: DoctorStatus
  status_label: string
  status_reason: string | null
  full_name: string
  email: string
  email_verified: boolean
  phone: string | null
  registration_number: string | null
  medical_council: string | null
  qualifications: string | null
  years_experience: number | null
  hospital: string | null
  city: string | null
  specialty: { code: string; name: string } | null
  source: string
  submitted_at: string
  updated_at: string
  decided_at: string | null
  documents: DoctorDocument[]
  history: ApplicationEvent[]
  can_edit: boolean
  can_resubmit: boolean
  // admin view only
  user_id?: number
  account_active?: boolean
  decided_by?: { name: string; email: string } | null
  allowed_actions?: string[]
  email_sent?: boolean
}

export interface ApplicationRow {
  id: number
  status: DoctorStatus
  full_name: string
  email: string
  email_verified: boolean
  registration_number: string | null
  medical_council: string | null
  specialty: string | null
  years_experience: number | null
  document_count: number
  source: string
  submitted_at: string
  updated_at: string
}

export interface RegistrationOptions {
  specialties: { code: string; name: string }[]
  medical_councils: string[]
  document_types: { code: string; label: string }[]
  accepted_file_types: string[]
  max_file_mb: number
  max_files: number
}

export interface RegisterResult {
  verification_required: boolean
  email: string
  email_sent: boolean
  message: string
}

export interface Patient {
  id: number
  full_name: string
  email: string
  age: number | null
  date_of_birth: string | null
  gender: string | null
  phone: string | null
  address: string | null
  city: string | null
  blood_group: string | null
  height_cm: number | null
  weight_kg: number | null
  preferred_language: string | null
  emergency_contact_name: string | null
  emergency_contact_phone: string | null
  smoking_status: string | null
  alcohol_use: string | null
  notes: string | null
  consent_data_processing: boolean
  consent_share_with_doctors: boolean
  consent_updated_at: string | null
  created_at: string
}

export interface Condition { id: number; name: string; status: string; onset_date: string | null; notes: string | null; source: string; created_at: string; duplicate_of?: number | null }
export interface Allergy { id: number; substance: string; reaction: string | null; severity: string | null; source: string; created_at: string; duplicate_of?: number | null }
export interface Medication {
  id: number; name: string; dosage: string | null; frequency: string | null; start_date: string | null; end_date: string | null
  active: boolean; notes: string | null; source: string; created_at: string; duplicate_of?: number | null
}
export interface History { conditions: Condition[]; allergies: Allergy[]; medications: Medication[] }

export interface RedFlag { code: string; title: string; level: RiskLevel; advice: string; matched: string[] }
export interface Source { n: number; title: string; section: string; source_name: string | null; source_url: string | null; score: number; cited: boolean }

export interface MessageMeta {
  reply?: string
  follow_up_questions?: string[]
  intent?: string
  needs_more_info?: boolean
  risk_level?: RiskLevel
  red_flags?: RedFlag[]
  sources?: Source[]
  patient_context_used?: {
    conditions: string[]; medications: string[]; allergies: string[]; previous_consultations: number; is_new_patient: boolean
    previous_consultation_list?: { id: number; date: string; title: string }[]
    memory_items?: { kind: string; date: string | null }[]
    reports_considered?: string[]
    earlier_messages_compressed?: number
    questions_already_answered?: number
  }
  history_updates?: { type: string; name: string; note?: string }[]
  ai_available?: boolean
  model?: string
  timings?: Record<string, number>
}

export interface Message {
  id: number
  role: 'user' | 'assistant'
  content: string
  language: string
  input_mode: 'text' | 'voice'
  meta: MessageMeta | null
  created_at: string
}

export interface Symptom { id: number; name: string; duration: string | null; severity: string | null; onset: string | null; notes: string | null; created_at: string }

export interface PossibleCondition { name: string; likelihood: 'low' | 'moderate' | 'high'; rationale: string }

export interface Assessment {
  id: number
  possible_conditions: PossibleCondition[] | null
  risk_level: RiskLevel
  red_flags: RedFlag[] | null
  reasoning: string | null
  recommendations: string[] | null
  self_care: string[] | null
  when_to_seek_care: string[] | null
  sources: Source[] | null
  confidence: number | null
  model_name: string | null
  created_at: string
}

export interface ConsultationSummary {
  id: number
  patient_id: number
  title: string
  status: 'active' | 'completed'
  presenting_complaint: string | null
  summary: string | null
  risk_level: RiskLevel
  language: string
  started_at: string
  ended_at: string | null
  reviewed_at: string | null
  message_count: number
  last_message_at: string | null
  last_message_preview: string | null
}

export interface ConsultationDetail extends ConsultationSummary {
  messages: Message[]
  symptoms: Symptom[]
  assessments: Assessment[]
  doctor_note: string | null
  patient_name: string | null
  recommendation: Recommendation
}

export interface TurnResult {
  user_message: Message
  assistant_message: Message
  consultation: ConsultationSummary
  symptoms: Symptom[]
  assessment: Assessment | null
  history_updates: { type: string; name: string; note?: string }[]
  recommendation: Recommendation
}

export type Urgency = 'routine' | 'soon' | 'urgent' | 'emergency'
export type VerificationStatus = 'verified' | 'unverified' | 'demo'

export interface DirectoryDoctor {
  id: number; full_name: string; specialty: string; specialty_code: string; qualifications: string | null
  hospital: string | null; address: string | null; city: string | null; state: string | null; phone: string | null; email: string | null
  consultation_info: string | null; languages: string | null
  verification_status: VerificationStatus; verification_source: string | null; verified_at: string | null
  is_active?: boolean; registration_number?: string | null; user_id?: number | null
}

export interface Recommendation {
  needed: boolean
  urgency?: Urgency
  reason?: string
  specialty?: { code: string; name: string } | null
  doctors?: DirectoryDoctor[]
  directory_note?: string | null
  disclaimer?: string
  basis?: { matched?: string[]; rule?: string; red_flags?: string[] }
}

export interface SpecialtyInfo { code: string; name: string; description: string | null }

export interface Report {
  id: number; patient_id: number; title: string; report_type: string; report_date: string | null; original_filename: string
  content_type: string | null; size_bytes: number; notes: string | null; uploaded_at: string; has_text: boolean; text_preview: string | null; text?: string | null
  values?: { name: string; result: string; reference: string; status: string }[]
}

export interface Health {
  status: string
  database: { online: boolean; engine?: string }
  llm: { provider: string; online: boolean; model: string; model_available?: boolean; embedding_available?: boolean; installed_models?: string[] }
  vector_db: { online: boolean; engine?: string; knowledge_chunks?: number; memory_items?: number }
  speech: { engine: string; model: string; loaded: boolean }
  disclaimer: string
}

export interface Analytics {
  appointments?: Record<string, number>
  total_consultations: number
  active_consultations: number
  completed_consultations: number
  high_risk_consultations: number
  risk_distribution: { level: RiskLevel; count: number }[]
  top_symptoms: { name: string; count: number }[]
  daily: { date: string; count: number }[]
  monthly: { month: string; count: number }[]
  total_patients?: number
  total_users?: number
}

export type PipelineEvent =
  | { type: 'stage'; stage: string; label: string }
  | { type: 'context'; patient_context: unknown }
  | { type: 'knowledge'; sources: Omit<Source, 'n' | 'cited'>[] }
  | { type: 'result'; data: TurnResult }
  | { type: 'error'; detail: string }

// ---------- appointments ----------
export interface BookableDoctor {
  id: number; full_name: string; specialty_code: string | null; specialty: string | null; qualifications: string | null
  hospital: string | null; city: string | null; years_experience: number | null; next_available: string | null
}
export interface OpenSlot { id: number; starts_at: string; ends_at: string }
export type AppointmentStatus = 'booked' | 'completed' | 'cancelled'
export interface Appointment {
  id: number; status: AppointmentStatus; starts_at: string; ends_at: string; upcoming: boolean
  reason: string | null; share_records: boolean; consultation_id: number | null; consultation_title: string | null
  cancelled_by: 'patient' | 'doctor' | null; cancel_reason: string | null; cancelled_at: string | null; created_at: string
  doctor: { id: number; full_name: string; specialty: string | null; hospital: string | null; city: string | null }
  patient?: { id: number; full_name: string; age: number | null; gender: string | null }
  doctor_assessment: string | null; follow_up_instructions: string | null; follow_up_date: string | null; completed_at: string | null
  clinical_observations?: string | null; notes_updated_at?: string | null
}
export interface CalendarSlot {
  id: number; starts_at: string; ends_at: string; status: 'open' | 'blocked' | 'booked'
  appointment_id: number | null; patient_name: string | null
}
export interface DoctorCalendar { slots: CalendarSlot[]; appointments: Appointment[] }
export interface AppointmentWorkspace {
  appointment: Appointment
  records_access: 'appointment' | 'general' | null
  profile: Patient | null; history: History | null; consultation: ConsultationDetail | null
  previous_consultations: ConsultationSummary[]; reports: Report[]
}
