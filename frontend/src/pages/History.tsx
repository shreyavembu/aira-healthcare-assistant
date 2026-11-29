import { HeartPulse, Pencil, Pill, Plus, ShieldAlert, Trash2, X } from 'lucide-react'
import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Badge, Button, Card, CardHeader, ErrorBox, Field, Input, PageHeader, Select, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { cap, formatDate } from '../lib/format'
import type { Allergy, Condition, History as H, Medication } from '../lib/types'

type Kind = 'conditions' | 'allergies' | 'medications'

const SOURCE: Record<string, { label: string; tone: 'slate' | 'brand' | 'violet' | 'blue' }> = {
  patient: { label: 'entered by you', tone: 'slate' },
  conversation: { label: 'from a conversation', tone: 'brand' },
  doctor: { label: 'Doctor', tone: 'violet' },
  report: { label: 'From report', tone: 'blue' },
}

const EMPTY: Record<Kind, Record<string, string | boolean>> = {
  conditions: { name: '', status: 'active', onset_date: '', notes: '' },
  allergies: { substance: '', reaction: '', severity: '' },
  medications: { name: '', dosage: '', frequency: '', start_date: '', end_date: '', active: true, notes: '' },
}

export default function History() {
  const [data, setData] = useState<H | null>(null)
  const [editing, setEditing] = useState<{ kind: Kind; id: number | null; values: Record<string, string | boolean> } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const load = () => api.get<H>('/history').then(setData).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])

  const open = (kind: Kind, item?: Condition | Allergy | Medication) => {
    const values = { ...EMPTY[kind] }
    if (item) for (const k of Object.keys(values)) values[k] = (item as unknown as Record<string, string | boolean | null>)[k] ?? (typeof values[k] === 'boolean' ? false : '')
    setEditing({ kind, id: item?.id ?? null, values })
  }

  const save = async (e: FormEvent) => {
    e.preventDefault()
    if (!editing) return
    setSaving(true)
    setError(null)
    const body = Object.fromEntries(Object.entries(editing.values).map(([k, v]) => [k, v === '' ? null : v]))
    try {
      if (editing.id) await api.put(`/history/${editing.kind}/${editing.id}`, body)
      else await api.post(`/history/${editing.kind}`, body)
      setEditing(null)
      await load()
    } catch (err) { setError((err as Error).message) } finally { setSaving(false) }
  }

  const remove = async (kind: Kind, id: number) => {
    if (!confirm('Remove this entry from your medical history?')) return
    await api.del(`/history/${kind}/${id}`)
    load()
  }

  if (!data) return <Spinner />
  const v = editing?.values ?? {}
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setEditing((ed) => ed && { ...ed, values: { ...ed.values, [k]: e.target.type === 'checkbox' ? (e.target as HTMLInputElement).checked : e.target.value } })

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <PageHeader title="health record" subtitle="aira uses this in every consultation, so you don't have to repeat yourself. items picked up from your conversations are labelled, please check them." />
      <ErrorBox message={error} />

      <div className="mt-4 space-y-6">
        <Section title="Conditions" icon={<HeartPulse className="h-5 w-5" />} onAdd={() => open('conditions')} empty={!data.conditions.length}>
          {primary(data.conditions).map((c) => (
            <Row key={c.id} title={c.name} source={c.source} onEdit={() => open('conditions', c)} onDelete={() => remove('conditions', c.id)}
              duplicates={dupsOf(data.conditions, c.id).map((d) => ({ id: d.id, label: d.name, date: d.created_at, onDelete: () => remove('conditions', d.id) }))}
              meta={<><Badge tone={c.status === 'resolved' ? 'slate' : c.status === 'chronic' ? 'violet' : 'brand'}>{cap(c.status)}</Badge>{c.onset_date && <span>Since {formatDate(c.onset_date)}</span>}{c.notes && <span className="truncate">{c.notes}</span>}</>} />
          ))}
        </Section>
        <Section title="Medications" icon={<Pill className="h-5 w-5" />} onAdd={() => open('medications')} empty={!data.medications.length}>
          {primary(data.medications).sort((a, b) => Number(b.active) - Number(a.active)).map((m) => (
            <Row key={m.id} title={[m.name, m.dosage].filter(Boolean).join(' · ')} source={m.source} onEdit={() => open('medications', m)} onDelete={() => remove('medications', m.id)}
              duplicates={dupsOf(data.medications, m.id).map((d) => ({ id: d.id, label: [d.name, d.dosage].filter(Boolean).join(' · '), date: d.created_at, onDelete: () => remove('medications', d.id) }))}
              meta={<><Badge tone={m.active ? 'brand' : 'slate'}>{m.active ? 'current' : 'past, no longer taken'}</Badge>{m.frequency && <span>{m.frequency}</span>}{m.start_date && <span>From {formatDate(m.start_date)}</span>}{m.end_date && <span>to {formatDate(m.end_date)}</span>}</>} />
          ))}
        </Section>
        <Section title="Allergies" icon={<ShieldAlert className="h-5 w-5" />} onAdd={() => open('allergies')} empty={!data.allergies.length}>
          {primary(data.allergies).map((a) => (
            <Row key={a.id} title={a.substance} source={a.source} onEdit={() => open('allergies', a)} onDelete={() => remove('allergies', a.id)}
              duplicates={dupsOf(data.allergies, a.id).map((d) => ({ id: d.id, label: d.substance, date: d.created_at, onDelete: () => remove('allergies', d.id) }))}
              meta={<>{a.severity && <Badge tone="amber">{cap(a.severity)}</Badge>}{a.reaction && <span>{a.reaction}</span>}</>} />
          ))}
        </Section>
      </div>

      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4" role="dialog" aria-modal>
          <Card className="w-full max-w-md">
            <form onSubmit={save}>
              <CardHeader title={`${editing.id ? 'Edit' : 'Add'} ${editing.kind === 'allergies' ? 'allergy' : editing.kind.slice(0, -1)}`}
                action={<button type="button" onClick={() => setEditing(null)} className="rounded p-1 text-slate-400 hover:bg-slate-100" aria-label="Close"><X className="h-5 w-5" /></button>} />
              <div className="space-y-3 px-6 pb-5 pt-2">
                {editing.kind === 'conditions' && <>
                  <Field label="Condition" id="n"><Input id="n" required value={v.name as string} onChange={set('name')} placeholder="e.g. Asthma" /></Field>
                  <div className="grid grid-cols-2 gap-3">
                    <Field label="Status" id="s"><Select id="s" value={v.status as string} onChange={set('status')}><option value="active">Active</option><option value="chronic">Chronic</option><option value="resolved">Resolved</option><option value="suspected">Suspected</option></Select></Field>
                    <Field label="Since" id="d"><Input id="d" type="date" value={v.onset_date as string} onChange={set('onset_date')} /></Field>
                  </div>
                  <Field label="Notes" id="no"><Input id="no" value={v.notes as string} onChange={set('notes')} /></Field>
                </>}
                {editing.kind === 'allergies' && <>
                  <Field label="Substance" id="n"><Input id="n" required value={v.substance as string} onChange={set('substance')} placeholder="e.g. Penicillin" /></Field>
                  <Field label="Reaction" id="r"><Input id="r" value={v.reaction as string} onChange={set('reaction')} placeholder="e.g. Rash" /></Field>
                  <Field label="Severity" id="s"><Select id="s" value={v.severity as string} onChange={set('severity')}><option value="">Unknown</option><option value="mild">Mild</option><option value="moderate">Moderate</option><option value="severe">Severe</option></Select></Field>
                </>}
                {editing.kind === 'medications' && <>
                  <Field label="Medication" id="n"><Input id="n" required value={v.name as string} onChange={set('name')} placeholder="e.g. Salbutamol inhaler" /></Field>
                  <div className="grid grid-cols-2 gap-3">
                    <Field label="Dosage" id="do"><Input id="do" value={v.dosage as string} onChange={set('dosage')} placeholder="100 mcg" /></Field>
                    <Field label="Frequency" id="f"><Input id="f" value={v.frequency as string} onChange={set('frequency')} placeholder="As needed" /></Field>
                    <Field label="Start date" id="sd"><Input id="sd" type="date" value={v.start_date as string} onChange={set('start_date')} /></Field>
                    <Field label="End date" id="ed"><Input id="ed" type="date" value={v.end_date as string} onChange={set('end_date')} /></Field>
                  </div>
                  <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-brand-600" checked={v.active as boolean} onChange={set('active')} /> Currently taking</label>
                </>}
              </div>
              <div className="flex justify-end gap-2 border-t border-slate-100 px-6 py-3">
                <Button type="button" variant="secondary" onClick={() => setEditing(null)}>Cancel</Button>
                <Button type="submit" loading={saving}>Save</Button>
              </div>
            </form>
          </Card>
        </div>
      )}
    </div>
  )
}

function Section({ title, icon, onAdd, empty, children }: { title: string; icon: ReactNode; onAdd: () => void; empty: boolean; children: ReactNode }) {
  return (
    <Card>
      <CardHeader title={title} icon={icon} action={<Button variant="secondary" onClick={onAdd}><Plus className="h-4 w-4" /> Add</Button>} />
      {empty ? <p className="px-5 py-6 text-sm text-slate-400">Nothing recorded yet.</p> : <ul className="divide-y divide-slate-100">{children}</ul>}
    </Card>
  )
}

type Dup = { id: number; label: string; date: string; onDelete: () => void }
const primary = <T extends { duplicate_of?: number | null }>(items: T[]) => items.filter((x) => !x.duplicate_of)
const dupsOf = <T extends { id: number; duplicate_of?: number | null }>(items: T[], id: number) => items.filter((x) => x.duplicate_of === id)

function Row({ title, meta, source, onEdit, onDelete, duplicates = [] }: { title: string; meta: ReactNode; source: string; onEdit: () => void; onDelete: () => void; duplicates?: Dup[] }) {
  const s = SOURCE[source] ?? SOURCE.patient
  return (
    <li className="flex items-center gap-3 px-6 py-3">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2"><span className="font-medium text-slate-900">{title}</span><Badge tone={s.tone}>{s.label}</Badge></div>
        <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">{meta}</div>
        {duplicates.map((d) => (
          <div key={d.id} className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span>also picked up from a conversation on {formatDate(d.date)} ({d.label}), the same item</span>
            <button onClick={d.onDelete} className="text-brand-700 hover:underline">remove repeat</button>
          </div>
        ))}
      </div>
      <button onClick={onEdit} className="rounded p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700" aria-label={`Edit ${title}`}><Pencil className="h-4 w-4" /></button>
      <button onClick={onDelete} className="rounded p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600" aria-label={`Delete ${title}`}><Trash2 className="h-4 w-4" /></button>
    </li>
  )
}
