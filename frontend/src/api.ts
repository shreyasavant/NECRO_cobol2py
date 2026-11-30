import type {
  Benchmarks, Contract, ExecResult, GhostView, Health, NecroEvent, ProgramDetail, ProgramSummary, Report, RunDetail, RunMode, RunSummary,
} from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function errorText(r: Response): Promise<string> {
  const t = await r.text()
  try {
    const j = JSON.parse(t)
    if (typeof j.detail === 'string') return j.detail
    if (j.detail !== undefined) return JSON.stringify(j.detail)
  } catch { /* not JSON */ }
  return t || r.statusText
}

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  let r: Response
  try {
    r = await fetch(url, init)
  } catch (e) {
    throw new ApiError(0, `Cannot reach the NECRO backend (${e instanceof Error ? e.message : String(e)}). Is it running on port 8000?`)
  }
  if (!r.ok) throw new ApiError(r.status, await errorText(r))
  const ct = r.headers.get('content-type') ?? ''
  return (ct.includes('json') ? r.json() : r.text()) as Promise<T>
}

const post = <T>(url: string, body: unknown) =>
  req<T>(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

export const api = {
  health: () => req<Health>('/api/health'),
  programs: () => req<ProgramSummary[]>('/api/programs'),
  program: (id: string) => req<ProgramDetail>(`/api/programs/${encodeURIComponent(id)}`),
  contract: (id: string) => req<Contract>(`/api/programs/${encodeURIComponent(id)}/contract`),
  upload: (id: string, source: string) => post<ProgramSummary>('/api/programs', { id, source }),
  runs: () => req<RunSummary[]>('/api/runs'),
  run: (id: string) => req<RunDetail>(`/api/runs/${id}`),
  events: (id: string, after = 0) => req<NecroEvent[]>(`/api/runs/${id}/events?after=${after}`),
  startRun: (program_id: string, mode: RunMode, seed?: number, max_iterations?: number) =>
    post<{ run_id: string }>('/api/runs', { program_id, mode, ...(seed !== undefined ? { seed } : {}), ...(max_iterations !== undefined ? { max_iterations } : {}) }),
  ghost: (id: string, n: number | 'heldout') => req<GhostView>(`/api/runs/${id}/artifacts/validation_${n}?view=ghost`),
  report: (id: string) => req<Report>(`/api/runs/${id}/report`),
  execute: (program_id: string, input: Record<string, string>, implementation: string) =>
    post<ExecResult>('/api/execute', { program_id, input, implementation }),
  benchmarks: () => req<Benchmarks>('/api/benchmarks'),
}

export const STREAM_EVENT_TYPES = [
  'run_started', 'stage', 'llm_call', 'suite_built', 'legacy_executed', 'differential_done', 'counterexample',
  'validation_done', 'reference_verified', 'reference_modified', 'run_finished', 'error',
]

export const errMsg = (e: unknown): string => (e instanceof Error ? e.message : String(e))
