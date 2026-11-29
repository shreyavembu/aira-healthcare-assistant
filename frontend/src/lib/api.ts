import type { PipelineEvent } from './types'

const TOKEN_KEY = 'aira.token'

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
}

export class ApiError extends Error {
  status: number
  /** Machine-readable reason when the server sends one, e.g. 'email_not_verified', 'otp_cooldown'. */
  code?: string
  /** The full structured error detail (e.g. { email, retry_after }). */
  data?: Record<string, unknown>
  constructor(status: number, message: string, code?: string, data?: Record<string, unknown>) {
    super(message)
    this.status = status
    this.code = code
    this.data = data
  }
}

/** Display rule: no em or en dashes anywhere in the interface, including text written by the AI or stored on the server. */
export const tidyText = (s: string) => s.replace(/\s*[\u2014\u2013]\s*/g, (m) => (/^\s/.test(m) || /\s$/.test(m) ? ', ' : '-'))
export function tidy<T>(v: T): T {
  if (typeof v === 'string') return tidyText(v) as T
  if (Array.isArray(v)) return v.map(tidy) as T
  if (v && typeof v === 'object') return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, tidy(x)])) as T
  return v
}

let onUnauthorized: () => void = () => {}
export const setUnauthorizedHandler = (fn: () => void) => { onUnauthorized = fn }

function headers(extra?: HeadersInit): Headers {
  const h = new Headers(extra)
  const t = tokenStore.get()
  if (t) h.set('Authorization', `Bearer ${t}`)
  return h
}

async function handle<T>(res: Response): Promise<T> {
  if (res.status === 401) onUnauthorized()
  if (!res.ok) {
    let msg = `Request failed (${res.status})`
    let code: string | undefined
    let data: Record<string, unknown> | undefined
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') msg = body.detail
      else if (Array.isArray(body.detail)) msg = body.detail.map((d: { loc?: string[]; msg: string }) => `${d.loc?.slice(-1)[0] ?? ''}: ${d.msg}`).join('; ')
      else if (body.detail && typeof body.detail === 'object') {
        data = body.detail
        if (typeof body.detail.message === 'string') msg = body.detail.message
        if (typeof body.detail.code === 'string') code = body.detail.code
      }
    } catch { /* non-JSON error */ }
    throw new ApiError(res.status, msg, code, data)
  }
  if (res.status === 204) return undefined as T
  return tidy(await res.json()) as T
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: headers(body !== undefined ? { 'Content-Type': 'application/json' } : undefined),
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(0, 'Cannot reach the AIRA server. Is the backend running?')
  }
  return handle<T>(res)
}

export const api = {
  get: <T>(path: string) => request<T>('GET', path),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body ?? {}),
  put: <T>(path: string, body: unknown) => request<T>('PUT', path, body),
  patch: <T>(path: string, body: unknown) => request<T>('PATCH', path, body),
  del: <T = void>(path: string) => request<T>('DELETE', path),
  upload: async <T>(path: string, form: FormData): Promise<T> => {
    let res: Response
    try {
      res = await fetch(`/api${path}`, { method: 'POST', headers: headers(), body: form })
    } catch {
      throw new ApiError(0, 'Cannot reach the AIRA server.')
    }
    return handle<T>(res)
  },
  fileUrl: async (path: string): Promise<string> => {
    const res = await fetch(`/api${path}`, { headers: headers() })
    if (!res.ok) throw new ApiError(res.status, 'Could not open file')
    return URL.createObjectURL(await res.blob())
  },
}

/** POST that returns a Server-Sent-Events stream of AIRA pipeline events. */
export async function streamTurn(path: string, body: unknown, onEvent: (e: PipelineEvent) => void, signal?: AbortSignal) {
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      method: 'POST',
      headers: headers({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(body),
      signal,
    })
  } catch {
    throw new ApiError(0, 'Cannot reach the AIRA server. Is the backend running?')
  }
  if (!res.ok || !res.body) return handle(res)
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let idx
    while ((idx = buffer.indexOf('\n\n')) >= 0) {
      const chunk = buffer.slice(0, idx)
      buffer = buffer.slice(idx + 2)
      const line = chunk.split('\n').find((l) => l.startsWith('data: '))
      if (line) onEvent(tidy(JSON.parse(line.slice(6))) as PipelineEvent)
    }
  }
}
