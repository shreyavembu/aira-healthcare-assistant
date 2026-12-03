import { BookOpen, ExternalLink, Search } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Badge, Button, Card, CardHeader, ErrorBox, Input, PageHeader, Spinner } from '../components/ui'
import { api } from '../lib/api'

interface Doc { id: number; doc_key: string; title: string; source_name: string | null; source_url: string | null; chunk_count: number }
interface Hit { title: string; section: string; source_name: string | null; source_url: string | null; score: number; text: string }

export default function Knowledge() {
  const [docs, setDocs] = useState<{ vector_chunks: number | null; documents: Doc[] } | null>(null)
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<Hit[] | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => { api.get<typeof docs>('/knowledge/documents').then(setDocs).catch((e) => setError(e.message)) }, [])

  const search = async (e: FormEvent) => {
    e.preventDefault()
    if (q.trim().length < 2) return
    setLoading(true); setError(null)
    try { setHits((await api.get<{ results: Hit[] }>(`/knowledge/search?q=${encodeURIComponent(q)}&k=5`)).results) } catch (err) { setError((err as Error).message) } finally { setLoading(false) }
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <PageHeader title="Medical Knowledge Base" subtitle="The documents AIRA looks things up in. Search to see what AIRA would retrieve for a question." />
      <Card className="mb-6">
        <form onSubmit={search} className="flex gap-2 p-4">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. warning signs of dengue, asthma attack, fever for 3 days" className="pl-9" aria-label="Search knowledge" />
          </div>
          <Button type="submit" loading={loading}>Search</Button>
        </form>
        {error && <div className="px-4 pb-4"><ErrorBox message={error} /></div>}
        {hits && (
          <ul className="divide-y divide-slate-100 border-t border-slate-100">
            {hits.length === 0 && <li className="px-6 pb-5 pt-2 text-sm text-slate-500">No relevant passages found.</li>}
            {hits.map((h, i) => (
              <li key={i} className="px-6 pb-5 pt-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-slate-900">{h.title}</span><span className="text-sm text-slate-500">· {h.section}</span>
                  <Badge tone="brand">Relevance {h.score.toFixed(2)}</Badge>
                </div>
                <p className="mt-1.5 whitespace-pre-wrap text-sm text-slate-600">{h.text.split('\n').slice(1).join('\n')}</p>
                {h.source_url && <a href={h.source_url} target="_blank" rel="noreferrer" className="mt-1 inline-flex items-center gap-1 text-xs text-brand-700 hover:underline">{h.source_name} <ExternalLink className="h-3 w-3" /></a>}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <CardHeader title="Documents" icon={<BookOpen className="h-5 w-5" />} subtitle={docs ? `${docs.documents.length} documents · ${docs.vector_chunks ?? '?'} vector chunks in Qdrant` : undefined} />
        {!docs ? <Spinner /> : (
          <ul className="grid gap-px bg-slate-100 sm:grid-cols-2 [&>*]:min-w-0">
            {docs.documents.map((d) => (
              <li key={d.id} className="bg-white px-6 py-3">
                <div className="font-medium text-slate-900">{d.title}</div>
                <div className="mt-0.5 flex items-center gap-2 text-xs text-slate-500">
                  <span>{d.chunk_count} chunks</span>
                  {d.source_url && <a href={d.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 truncate text-brand-700 hover:underline">{d.source_name} <ExternalLink className="h-3 w-3 shrink-0" /></a>}
                </div>
              </li>
            ))}
          </ul>
        )}
        <p className="border-t border-slate-100 px-6 py-3 text-xs text-slate-500">These are concise summaries written for this academic prototype that paraphrase public patient guidance (NHS, WHO, CDC, MedlinePlus). They have not been clinically reviewed.</p>
      </Card>
    </div>
  )
}
