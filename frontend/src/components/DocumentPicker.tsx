import { FileText, Paperclip, X } from 'lucide-react'
import { useRef, useState } from 'react'
import { formatBytes } from '../lib/access'
import type { RegistrationOptions } from '../lib/types'
import { Select } from './ui'

export interface PickedDocument { type: string; file: File }

/** Choose credential files with a document type each. Checks type/size/count in the browser; the server checks again. */
export default function DocumentPicker({ options, value, onChange, existing = 0, defaultType = 'registration_certificate' }: {
  options: RegistrationOptions
  value: PickedDocument[]
  onChange: (docs: PickedDocument[]) => void
  existing?: number
  defaultType?: string
}) {
  const [type, setType] = useState(defaultType)
  const [error, setError] = useState<string | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const label = (code: string) => options.document_types.find((d) => d.code === code)?.label ?? code
  const accept = options.accepted_file_types.join(',')

  const add = (files: FileList | null) => {
    setError(null)
    if (!files?.length) return
    const next = [...value]
    for (const file of Array.from(files)) {
      const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
      if (!options.accepted_file_types.includes(ext)) { setError(`"${file.name}": only PDF, JPG or PNG files are accepted.`); continue }
      if (file.size === 0) { setError(`"${file.name}" is empty.`); continue }
      if (file.size > options.max_file_mb * 1024 * 1024) { setError(`"${file.name}" is larger than ${options.max_file_mb} MB.`); continue }
      if (existing + next.length >= options.max_files) { setError(`At most ${options.max_files} documents.`); break }
      next.push({ type, file })
    }
    onChange(next)
    if (input.current) input.current.value = ''
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row">
        <Select aria-label="document type" value={type} onChange={(e) => setType(e.target.value)} className="sm:flex-1">
          {options.document_types.map((d) => <option key={d.code} value={d.code}>{d.label}</option>)}
        </Select>
        <label className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100">
          <Paperclip className="h-4 w-4" /> choose file
          <input ref={input} type="file" accept={accept} multiple className="sr-only" data-testid="document-input" onChange={(e) => add(e.target.files)} />
        </label>
      </div>
      <p className="text-xs text-slate-500">PDF, JPG or PNG · up to {options.max_file_mb} MB each · at most {options.max_files} documents. Files are stored privately and only AIRA administrators can open them.</p>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {value.length > 0 && (
        <ul className="divide-y divide-slate-100 rounded-2xl bg-slate-50" aria-label="selected documents">
          {value.map((d, i) => (
            <li key={`${d.file.name}-${i}`} className="flex items-center gap-3 px-4 py-2.5 text-sm">
              <FileText className="h-4 w-4 shrink-0 text-slate-400" />
              <div className="min-w-0 flex-1">
                <div className="keep-case truncate text-slate-800">{d.file.name}</div>
                <div className="text-xs text-slate-500">{label(d.type)} · {formatBytes(d.file.size)}</div>
              </div>
              <button type="button" onClick={() => onChange(value.filter((_, j) => j !== i))} aria-label={`remove ${d.file.name}`}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-700"><X className="h-4 w-4" /></button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
