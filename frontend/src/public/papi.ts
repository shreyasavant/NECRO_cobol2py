// Typed client for the public demo API (backend/necro/public.py). Every value shown comes from these responses.
import { ApiError } from '../api'
import type { Contract, FieldDef, ProgramDetail } from '../types'

export interface PublicConfig {
  public_demo: boolean
  live_kiro_enabled: boolean
  live_kiro_public: boolean
  max_test_cases: number
  max_concurrent_jobs: number
  job_timeout_s: number
  run_ttl_s: number
  sandbox: string | null
  programs: string[]
}

export interface VersionInfo { key: string; label: string; provenance: string; file: string; sha256: string; source: string }

export interface Counterexample {
  line: string
  original_line: string
  input: Record<string, unknown>
  legacy_line: string
  legacy: Record<string, unknown>
  modern_line: string | null
  modern: Record<string, unknown>
  error: string | null
  diff_fields: string[]
  category: string
  shrink_steps: number
  shrink_candidates_run: number
  cluster_size: number
}

export interface SuiteSummary {
  kind: string
  version: string
  impl_sha256: string
  seed: number
  n_cases: number
  by_origin: Record<string, number>
  n_mismatches: number
  n_invariant_violating_cases: number
  mismatch_categories: Record<string, number>
  clusters: { id: number; size: number; category: string; diff_fields: string[]; example_line: string }[]
  counterexamples: Counterexample[]
  invariants: { id: string; description: string; applicable_modern: number; violated_modern: number; applicable_legacy: number; violated_legacy: number }[]
  metamorphic: { id: string; description: string; applicable: number; violations_modern: number }[]
  determinism: { legacy: boolean; modern: boolean }
  passed: boolean
  wall_seconds: number
  sandbox: string
  regression: { n: number; failed: number }
}

export interface RepairInfo {
  version: string
  fixes_defect: string
  kind: string
  label: string
  provenance: string
  file: string
  sha256: string
  root_cause: string
  root_cause_author: string
  diff: string
  selection: { defect: string; version: string; resolves: number; of: number }[]
  addresses_counterexamples: string[]
  result: { development_passed: boolean; heldout_passed: boolean; development_mismatches: number; heldout_mismatches: number; regression_cases: number; regression_failed: number }
}

export interface ExampleResult { n: number; passed: number; cases: { input: Record<string, unknown>; input_line: string; legacy_line: string; modern_line: string | null; error: string | null; match: boolean }[] }

export interface PublicRun {
  id: string
  program_id: string
  status: string
  label: string
  stage: string
  busy: boolean
  seed: number
  current_version: string
  next_repair: string | null
  examples: ExampleResult | null
  validations: SuiteSummary[]
  repairs: RepairInfo[]
  error: string | null
  created: number
  finished: number | null
  expires_at: number
  n_events: number
}

export interface PublicEvent { seq: number; ts: number; type: string; payload: Record<string, unknown> }

export interface ExecResult {
  input_line: string
  legacy: { line: string; fields: Record<string, string> }
  modern: { line: string | null; error: string | null; fields: Record<string, string> }
  match: boolean
  mismatch: { diff_fields: string[] } | null
  version: string
  version_label: string
  sandbox: string
}

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  let r: Response
  try {
    r = await fetch(url, init)
  } catch (e) {
    throw new ApiError(0, `Cannot reach NECRO (${e instanceof Error ? e.message : String(e)}). The free host may be waking up; retry in a minute.`)
  }
  if (!r.ok) {
    let msg = r.statusText
    try {
      const j = await r.json()
      msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail ?? j)
    } catch { /* not json */ }
    throw new ApiError(r.status, msg)
  }
  return r.json() as Promise<T>
}

const post = <T>(url: string, body: unknown) =>
  req<T>(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

export const papi = {
  config: () => req<PublicConfig>('/api/config'),
  program: (id: string) => req<ProgramDetail>(`/api/programs/${encodeURIComponent(id)}`),
  versions: (id: string) => req<VersionInfo[]>(`/api/programs/${encodeURIComponent(id)}/versions`),
  contract: (id: string) => req<Contract>(`/api/programs/${encodeURIComponent(id)}/contract`),
  execute: (program_id: string, version: string, input: Record<string, string>) => post<ExecResult>('/api/execute', { program_id, version, input }),
  startRun: (program_id: string, seed: number) => post<{ run_id: string }>('/api/runs', { program_id, seed }),
  run: (id: string) => req<PublicRun>(`/api/runs/${encodeURIComponent(id)}`),
  repair: (id: string) => post<{ run_id: string }>(`/api/runs/${encodeURIComponent(id)}/repair`, { kind: 'reviewed' }),
  reportUrl: (id: string) => `/api/runs/${encodeURIComponent(id)}/report`,
  eventsUrl: (id: string) => `/api/runs/${encodeURIComponent(id)}/events`,
}

export type { FieldDef }

export const TERMINAL = new Set(['mismatch_found', 'passed', 'validated', 'unresolved', 'timeout', 'error'])

/** Map an SSE/JSON event to a one-line, evidence-only description. */
export function describe(e: PublicEvent): string {
  const p = e.payload as Record<string, any> // eslint-disable-line @typescript-eslint/no-explicit-any
  switch (e.type) {
    case 'run_started': return `run started · seed ${p.seed} · budget ${p.budget} cases`
    case 'stage': {
      const extra = p.n_cases !== undefined ? ` · ${p.n_cases} cases · ${p.n_mismatches} mismatches` : p.n !== undefined ? ` · ${p.passed}/${p.n} passed` : p.selected ? ` · selected fix ${p.selected}` : ''
      return `${p.stage} ${p.status}${extra}`
    }
    case 'suite_built': return `suite built · ${p.n_cases} cases ${JSON.stringify(p.by_origin)}`
    case 'legacy_executed': return `COBOL executed ${p.n} records`
    case 'differential_done': return `differential comparison · ${p.n_mismatches} mismatches`
    case 'counterexample': return `counterexample ${p.line} (${p.category}, ${p.shrink_steps} shrink steps)`
    case 'validation_done': return `validation ${p.passed ? 'passed' : 'failed'} · ${p.n_mismatches} mismatches`
    case 'repair_applied': return `pre-reviewed fix ${p.fixes_defect} applied · ${String(p.sha256).slice(0, 12)}`
    case 'timeout': case 'error': return `${e.type}: ${p.error}`
    case 'idle': return `job finished · status ${p.status}`
    default: return e.type
  }
}
