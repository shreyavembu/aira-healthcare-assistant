import Disclaimer from '../components/Disclaimer'
import { Card, CardHeader, PageHeader } from '../components/ui'

const PIPELINE = [
  ['Patient', 'Text or voice input in the web app'],
  ['Speech-to-text', 'Whisper (faster-whisper, local), when voice is used'],
  ['Safety pre-check', 'Deterministic red-flag rules on the whole conversation (India emergency number 112, Tele-MANAS 14416)'],
  ['Patient history', 'Structured record (PostgreSQL) + semantic memory of past consultations & reports (Qdrant)'],
  ['Medical knowledge (RAG)', 'Hybrid vector search over curated public guidance (Qdrant + nomic-embed-text)'],
  ['Pretrained LLM', 'Qwen3 8B via Ollama (the original model; a medically fine-tuned version exists but is not used, see the audit), returns structured JSON: intent, symptoms, follow-up questions, assessment'],
  ['Safety review', 'Rules re-run on extracted symptoms; risk can only be escalated; definitive diagnoses softened'],
  ['Store & display', 'Messages, symptoms, history updates, assessment and summary saved; result streamed to the UI'],
]

const MAPPING = [
  ['Frontend', 'React / Next.js / Three.js', 'React + Vite + TypeScript + Tailwind (avatar removed per dean)'],
  ['Backend', 'FastAPI / Node.js', 'FastAPI (Python)'],
  ['Database', 'PostgreSQL', 'PostgreSQL 14 via SQLAlchemy (SQLite fallback)'],
  ['Vector DB', 'Pinecone / Qdrant', 'Qdrant (embedded local mode)'],
  ['AI / LLM', 'OpenAI / Azure OpenAI', 'Ollama + Qwen3 8B (pluggable provider interface)'],
  ['Speech', '·', 'Whisper (faster-whisper, local, multilingual)'],
  ['Storage', 'AWS S3 / MinIO', 'Local filesystem object storage'],
  ['Deployment', 'Docker + Kubernetes', 'One-click start script (local Mac)'],
  ['Security', 'Auth, encryption, consent, audit, retention', 'JWT + bcrypt, RBAC, consent flags, audit log, retention purge'],
]

export default function About() {
  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <PageHeader title="how aira works" subtitle="what happens behind every message, and the technology used." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Conversation pipeline" />
          <ol className="divide-y divide-slate-100 px-6 pb-4">
            {PIPELINE.map(([t, d], i) => (
              <li key={t}>
                <div className="flex gap-3 py-2.5">
                  <span className="w-5 shrink-0 text-sm text-brand-600">{i + 1}.</span>
                  <div><div className="text-sm font-medium text-slate-900">{t}</div><div className="text-xs text-slate-500">{d}</div></div>
                </div>
              </li>
            ))}
          </ol>
        </Card>
        <div className="space-y-6">
          <Card>
            <CardHeader title="Architecture mapping" subtitle="the proposed stack and what this prototype uses locally" />
            <div className="overflow-x-auto px-6 pb-4">
              <table className="w-full text-left text-sm">
                <thead className="text-xs text-slate-500"><tr><th className="py-2">Layer</th><th>Proposed</th><th>AIRA prototype</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {MAPPING.map(([l, p, a]) => <tr key={l}><td className="py-2 pr-2 font-medium text-slate-900">{l}</td><td className="pr-2 text-slate-500">{p}</td><td className="text-slate-700">{a}</td></tr>)}
                </tbody>
              </table>
            </div>
          </Card>
          <Card>
            <CardHeader title="What AIRA is, and is not" />
            <ul className="space-y-2 px-6 pb-5 text-sm text-slate-600">
              <li>· it uses an existing pretrained model. nothing is trained from scratch.</li>
              <li>· Distinguishes retrieved knowledge (cited sources) from generated reasoning.</li>
              <li>· Safety rules work even if the AI model is offline.</li>
              <li>· Not a medical device, not clinically validated, not HIPAA certified.</li>
              <li>· Does not provide definitive diagnoses or prescribe medicines.</li>
            </ul>
          </Card>
          <Disclaimer />
        </div>
      </div>
    </div>
  )
}
