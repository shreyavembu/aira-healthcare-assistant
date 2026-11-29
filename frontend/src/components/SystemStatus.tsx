import clsx from 'clsx'
import { Cpu, Database, Mic, Network } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { Health } from '../lib/types'
import { Card, CardHeader } from './ui'

function Row({ icon, name, detail, ok, warn }: { icon: React.ReactNode; name: string; detail: string; ok: boolean; warn?: boolean }) {
  return (
    <li className="flex items-center gap-3 py-2.5">
      <div className="text-slate-400">{icon}</div>
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium text-slate-800">{name}</div>
        <div className="truncate text-xs text-slate-500">{detail}</div>
      </div>
      <span className={clsx('h-2.5 w-2.5 rounded-full', ok ? (warn ? 'bg-amber-400' : 'bg-emerald-500') : 'bg-red-500')}
        title={ok ? (warn ? 'Partially available' : 'Online') : 'Offline'} />
    </li>
  )
}

export default function SystemStatus() {
  const [h, setH] = useState<Health | null>(null)
  const [err, setErr] = useState(false)
  useEffect(() => {
    api.get<Health>('/health').then(setH).catch(() => setErr(true))
  }, [])

  return (
    <Card>
      <CardHeader title="AIRA system status" subtitle="Local AI components" />
      <ul className="divide-y divide-slate-100 px-5 pb-2">
        {err && <li className="py-3 text-sm text-red-600">Backend not reachable.</li>}
        {h && <>
          <Row icon={<Cpu className="h-4 w-4" />} name="Language model"
            detail={h.llm.online ? `${h.llm.model}${h.llm.model_available ? '' : ', not downloaded yet'} (Ollama)` : 'Ollama not running'}
            ok={h.llm.online} warn={h.llm.online && !h.llm.model_available} />
          <Row icon={<Network className="h-4 w-4" />} name="Medical knowledge (RAG)"
            detail={h.vector_db.online ? `${h.vector_db.knowledge_chunks ?? 0} chunks · ${h.vector_db.engine}` : 'Vector DB offline'}
            ok={h.vector_db.online} warn={!h.vector_db.knowledge_chunks} />
          <Row icon={<Database className="h-4 w-4" />} name="Database" detail={h.database.engine ?? 'offline'} ok={h.database.online} />
          <Row icon={<Mic className="h-4 w-4" />} name="Speech recognition" detail={`${h.speech.engine} (${h.speech.model})${h.speech.loaded ? ' · loaded' : ' · loads on first use'}`} ok />
        </>}
      </ul>
    </Card>
  )
}
