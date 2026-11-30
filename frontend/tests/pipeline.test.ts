import { describe, expect, it } from 'vitest'
import { foldEvents, initialPipeline, reducePipeline } from '../src/lib/pipeline'
import { nodeLines } from '../src/lib/nodeDetails'
import type { NecroEvent } from '../src/types'

let seq = 0
const ev = (type: string, payload: Record<string, unknown>, agent = 'orchestrator'): NecroEvent => ({ seq: ++seq, ts: 1e9 + seq, agent, type, payload })
const stage = (s: string, status: string, extra: Record<string, unknown> = {}) => ev('stage', { stage: s, status, ...extra })

// Mirrors the event order produced by backend/necro/orchestrator.py for a seeded run with one repair.
function seededRun(): NecroEvent[] {
  seq = 0
  return [
    ev('run_started', { seeded: true }),
    stage('LEGACY', 'started'),
    stage('LEGACY', 'completed', { source_sha256: 'abc123def4567890', sandbox: 'local', source_lines: 199, binary_sha256: 'ffee' }),
    stage('ARCHAEOLOGY', 'started'),
    stage('ARCHAEOLOGY', 'completed', { n_rules: 76, n_paragraphs: 6, n_fields: 10, reject_codes: ['R01', 'R02'] }),
    stage('SPECIFICATION', 'completed', { boundary_literals: 18, invariants: 12, metamorphic: 3 }),
    stage('RESURRECTION', 'started', { mode: 'seeded' }),
    ev('llm_call', { replayed: true }, 'resurrection'),
    stage('RESURRECTION', 'completed', { lines: 93, replayed: true, impl_sha256: '690883a21c9b' }),
    stage('TESTING', 'started', { iteration: 0 }),
    ev('suite_built', { n_cases: 11229 }, 'adversarial-testing'),
    stage('TESTING', 'completed', { iteration: 0, n_cases: 11229, n_mismatches: 3, passed: false }),
    stage('REPAIR', 'started', { iteration: 1, failing_clusters: 2 }),
    stage('REPAIR', 'completed', { iteration: 1, clusters_before: 2, clusters_after: null, replayed: true }),
    stage('TESTING', 'started', { iteration: 1 }),
    stage('TESTING', 'completed', { iteration: 1, n_cases: 11212, n_mismatches: 0, passed: true }),
    stage('VALIDATION', 'started', { heldout_seed: 777001 }),
    stage('VALIDATION', 'completed', { n_cases: 12731, n_mismatches: 0, passed: true }),
    stage('AUDIT', 'started'),
    stage('AUDIT', 'completed', { label: 'Behaviorally validated on executed tests' }),
    ev('run_finished', { outcome: 'VALIDATED', reason: '' }),
  ]
}

describe('reducePipeline', () => {
  it('starts with every node idle', () => {
    const s = initialPipeline()
    expect(Object.values(s.nodes).every((n) => n.status === 'idle')).toBe(true)
  })

  it('marks a stage running on started and done on completed', () => {
    const evs = seededRun()
    const mid = foldEvents(evs.slice(0, 4)) // up to ARCHAEOLOGY started
    expect(mid.nodes.LEGACY.status).toBe('done')
    expect(mid.nodes.ARCHAEOLOGY.status).toBe('running')
    expect(mid.nodes.TESTING.status).toBe('idle')
  })

  it('takes node details only from the stage event payload', () => {
    const s = foldEvents(seededRun())
    expect(s.nodes.ARCHAEOLOGY.details).toMatchObject({ n_rules: 76, n_paragraphs: 6 })
    expect(s.nodes.LEGACY.details.source_lines).toBe(199)
    expect(nodeLines('ARCHAEOLOGY', s.nodes.ARCHAEOLOGY)).toContain('76 rules')
    expect(nodeLines('RESURRECTION', s.nodes.RESURRECTION)).toContain('recorded response')
  })

  it('records the TESTING/REPAIR loop and counts re-entries', () => {
    const s = foldEvents(seededRun())
    expect(s.loop).toEqual([
      { iteration: 0, n_cases: 11229, n_mismatches: 3, passed: false },
      { iteration: 1, n_cases: 11212, n_mismatches: 0, passed: true },
    ])
    expect(s.nodes.TESTING.starts).toBe(2)
    expect(s.nodes.REPAIR.iteration).toBe(1)
  })

  it('reaches a finished state with all stages done', () => {
    const s = foldEvents(seededRun())
    expect(s.finished).toEqual({ outcome: 'VALIDATED', reason: '' })
    for (const st of ['LEGACY', 'ARCHAEOLOGY', 'SPECIFICATION', 'RESURRECTION', 'TESTING', 'REPAIR', 'VALIDATION', 'AUDIT'] as const) expect(s.nodes[st].status).toBe('done')
    expect(s.nodes.AUDIT.details.label).toBe('Behaviorally validated on executed tests')
  })

  it('ignores duplicate / replayed events (idempotent on reconnect)', () => {
    const evs = seededRun()
    const once = foldEvents(evs)
    const twice = [...evs, ...evs].reduce(reducePipeline, initialPipeline())
    expect(twice).toEqual(once)
  })

  it('marks the running stage failed on error and on run_finished', () => {
    seq = 0
    const s = foldEvents([ev('run_started', {}), stage('LEGACY', 'started'), ev('error', { error: 'boom' })])
    expect(s.nodes.LEGACY.status).toBe('failed')
    expect(s.errors).toEqual(['boom'])
    seq = 10
    const t = foldEvents([stage('REPAIR', 'started', { iteration: 1 }), stage('REPAIR', 'failed', { iteration: 1, error: 'stagnated' })].map((e, i) => ({ ...e, seq: i + 1 })))
    expect(t.nodes.REPAIR.status).toBe('failed')
    expect(nodeLines('REPAIR', t.nodes.REPAIR)).toContain('error: stagnated')
  })

  it('ignores stage events with unknown stage names', () => {
    seq = 0
    const s = foldEvents([stage('NOPE', 'started')])
    expect(Object.values(s.nodes).every((n) => n.status === 'idle')).toBe(true)
    expect(s.eventCount).toBe(1)
  })
})
