import type { NecroEvent, StageName } from '../types'

export const STAGES: StageName[] = ['LEGACY', 'ARCHAEOLOGY', 'SPECIFICATION', 'RESURRECTION', 'TESTING', 'REPAIR', 'VALIDATION', 'AUDIT']

export type NodeStatus = 'idle' | 'running' | 'done' | 'failed'

export interface NodeState {
  status: NodeStatus
  /** Number of times this stage emitted `started` (TESTING/REPAIR loop). */
  starts: number
  /** Last iteration number reported by a stage event, if any. */
  iteration: number | null
  /** Flattened payload of the most recent stage event (details come only from events). */
  details: Record<string, unknown>
  lastSeq: number | null
}

export interface LoopIteration {
  iteration: number
  n_cases: number
  n_mismatches: number
  passed: boolean
}

export interface PipelineState {
  nodes: Record<StageName, NodeState>
  loop: LoopIteration[]
  runStarted: boolean
  finished: { outcome: string; reason: string } | null
  errors: string[]
  lastSeq: number
  eventCount: number
}

const emptyNode = (): NodeState => ({ status: 'idle', starts: 0, iteration: null, details: {}, lastSeq: null })

export function initialPipeline(): PipelineState {
  const nodes = {} as Record<StageName, NodeState>
  for (const s of STAGES) nodes[s] = emptyNode()
  return { nodes, loop: [], runStarted: false, finished: null, errors: [], lastSeq: 0, eventCount: 0 }
}

const isStage = (s: unknown): s is StageName => typeof s === 'string' && (STAGES as string[]).includes(s)
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null)

/**
 * Pure reducer: folds one persisted event into pipeline state. Duplicate or out-of-order seq values
 * (SSE reconnect replays) are ignored so the result is idempotent.
 */
export function reducePipeline(state: PipelineState, ev: NecroEvent): PipelineState {
  if (ev.seq <= state.lastSeq) return state
  const next: PipelineState = { ...state, lastSeq: ev.seq, eventCount: state.eventCount + 1 }
  const p = ev.payload ?? {}
  switch (ev.type) {
    case 'run_started':
      next.runStarted = true
      return next
    case 'stage': {
      const stage = p.stage
      const status = p.status
      if (!isStage(stage)) return next
      const prev = state.nodes[stage]
      const { stage: _s, status: _st, ...details } = p
      let ns: NodeStatus = prev.status
      if (status === 'started') ns = 'running'
      else if (status === 'completed') ns = 'done'
      else if (status === 'failed') ns = 'failed'
      const node: NodeState = {
        status: ns,
        starts: prev.starts + (status === 'started' ? 1 : 0),
        iteration: num(p.iteration) ?? prev.iteration,
        details: status === 'started' ? { ...prev.details, ...details } : details,
        lastSeq: ev.seq,
      }
      next.nodes = { ...state.nodes, [stage]: node }
      if (stage === 'TESTING' && status === 'completed') {
        const it = num(p.iteration)
        if (it !== null) {
          const rec: LoopIteration = {
            iteration: it,
            n_cases: num(p.n_cases) ?? 0,
            n_mismatches: num(p.n_mismatches) ?? 0,
            passed: p.passed === true,
          }
          next.loop = [...state.loop.filter((l) => l.iteration !== it), rec].sort((a, b) => a.iteration - b.iteration)
        }
      }
      return next
    }
    case 'error':
    case 'reference_modified': {
      const msg = typeof p.error === 'string' ? p.error : ev.type
      next.errors = [...state.errors, msg]
      // An error aborts whichever stage is running.
      const nodes = { ...state.nodes }
      for (const s of STAGES) if (nodes[s].status === 'running') nodes[s] = { ...nodes[s], status: 'failed' }
      next.nodes = nodes
      return next
    }
    case 'run_finished': {
      next.finished = { outcome: String(p.outcome ?? ''), reason: String(p.reason ?? '') }
      // Any stage still marked running at run end did not complete.
      const nodes = { ...state.nodes }
      for (const s of STAGES) if (nodes[s].status === 'running') nodes[s] = { ...nodes[s], status: 'failed' }
      next.nodes = nodes
      return next
    }
    default:
      return next
  }
}

export function foldEvents(events: NecroEvent[]): PipelineState {
  return events.reduce(reducePipeline, initialPipeline())
}
