import { Search, UserRound } from 'lucide-react'
import { useEffect, useState } from 'react'
import { DoctorCard } from '../components/DoctorRecommendation'
import { Card, EmptyState, ErrorBox, Input, PageHeader, Select, Spinner } from '../components/ui'
import { api } from '../lib/api'
import type { DirectoryDoctor, SpecialtyInfo } from '../lib/types'

/** Browse AIRA's doctor directory. Only verified listings and clearly labelled demo records are shown. */
export default function FindDoctor() {
  const [specialties, setSpecialties] = useState<SpecialtyInfo[]>([])
  const [specialty, setSpecialty] = useState('')
  const [city, setCity] = useState('')
  const [showDemo, setShowDemo] = useState(true)
  const [doctors, setDoctors] = useState<DirectoryDoctor[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => { api.get<SpecialtyInfo[]>('/specialties').then(setSpecialties).catch((e) => setError(e.message)) }, [])
  useEffect(() => {
    const params = new URLSearchParams({ include_demo: String(showDemo) })
    if (specialty) params.set('specialty', specialty)
    if (city.trim()) params.set('city', city.trim())
    const t = setTimeout(() => {
      api.get<DirectoryDoctor[]>(`/doctors?${params}`).then(setDoctors).catch((e) => setError(e.message))
    }, 250)
    return () => clearTimeout(t)
  }, [specialty, city, showDemo])

  const selected = specialties.find((s) => s.code === specialty)
  const verifiedCount = doctors?.filter((d) => d.verification_status === 'verified').length ?? 0

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <PageHeader title="Doctor Directory" subtitle="Listings are added by administrators. Only verified listings are real doctors; demo listings are fictional." />
      <ErrorBox message={error} />
      <Card className="mb-4">
        <div className="grid gap-3 p-4 sm:grid-cols-3">
          <Select value={specialty} onChange={(e) => setSpecialty(e.target.value)} aria-label="Specialty">
            <option value="">All specialties</option>
            {specialties.map((s) => <option key={s.code} value={s.code}>{s.name}</option>)}
          </Select>
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <Input value={city} onChange={(e) => setCity(e.target.value)} placeholder="City" className="pl-9" aria-label="City" />
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-600">
            <input type="checkbox" className="h-4 w-4 accent-brand-600" checked={showDemo} onChange={(e) => setShowDemo(e.target.checked)} />
            Show demo (fictional) listings
          </label>
        </div>
        {selected?.description && <p className="border-t border-slate-100 px-4 py-2 text-xs text-slate-500">{selected.name}: {selected.description}</p>}
      </Card>
      {doctors === null ? <Spinner /> : doctors.length === 0 ? (
        <Card><EmptyState icon={<UserRound className="h-6 w-6" />} title="No listings found"
          text="There are no verified doctors matching these filters in AIRA's directory yet. Please consult a registered doctor of the relevant specialty." /></Card>
      ) : (
        <>
          <p className="mb-2 text-xs text-slate-500">{doctors.length} listing(s) · {verifiedCount} verified{doctors.length - verifiedCount > 0 ? ` · ${doctors.length - verifiedCount} demo (fictional)` : ''}</p>
          <ul className="grid gap-3 sm:grid-cols-2">{doctors.map((d) => <DoctorCard key={d.id} d={d} />)}</ul>
        </>
      )}
    </div>
  )
}
