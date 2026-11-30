import type { NodeState } from './pipeline'
import type { StageName } from '../types'

const s = (v: unknown, n = 10): string => (typeof v === 'string' ? v.slice(0, n) : '—')
const n = (v: unknown): string => (typeof v === 'number' ? v.toLocaleString('en-US') : '—')

/** Detail lines for a pipeline node. Every value is read from the persisted stage event payload. */
export function nodeLines(stage: StageName, node: NodeState): string[] {
  const d = node.details
  if (node.status === 'idle') return []
  switch (stage) {
    case 'LEGACY':
      return [`${n(d.source_lines)} source lines`, `sha ${s(d.source_sha256)}`, `bin ${s(d.binary_sha256)}`, `sandbox ${String(d.sandbox ?? '—')}`]
    case 'ARCHAEOLOGY':
      return [`${n(d.n_rules)} rules`, `${n(d.n_paragraphs)} paragraphs`, `${n(d.n_fields)} fields`, `${Array.isArray(d.reject_codes) ? d.reject_codes.length : '—'} reject codes`]
    case 'SPECIFICATION':
      return [`${n(d.boundary_literals)} boundary literals`, `${n(d.invariants)} invariants`, `${n(d.metamorphic)} metamorphic`]
    case 'RESURRECTION':
      return [`mode ${String(d.mode ?? '—')}`, `${n(d.lines)} lines`, `sha ${s(d.impl_sha256)}`, d.replayed === true ? 'recorded response' : d.replayed === false ? 'live LLM' : '']
        .filter(Boolean)
    case 'TESTING':
      return [`iteration ${n(node.iteration)}`, `${n(d.n_cases)} cases`, `${n(d.n_mismatches)} mismatches`, d.passed === true ? 'passed' : d.passed === false ? 'failed' : ''].filter(Boolean)
    case 'REPAIR':
      return [`iteration ${n(node.iteration)}`, d.clusters_before !== undefined ? `clusters ${n(d.clusters_before)} → ${d.clusters_after === null ? '?' : n(d.clusters_after)}` : `${n(d.failing_clusters)} failing clusters`,
        d.replayed === true ? 'recorded response' : d.replayed === false ? 'live LLM' : '', typeof d.error === 'string' ? `error: ${d.error}` : ''].filter(Boolean)
    case 'VALIDATION':
      return [`held-out seed ${n(d.heldout_seed)}`, `${n(d.n_cases)} cases`, `${n(d.n_mismatches)} mismatches`, d.passed === true ? 'passed' : d.passed === false ? 'failed' : ''].filter(Boolean)
    case 'AUDIT':
      return [typeof d.label === 'string' ? d.label : '']
        .filter(Boolean)
  }
}

export const STAGE_TITLE: Record<StageName, string> = {
  LEGACY: 'Legacy Source', ARCHAEOLOGY: 'Archaeology', SPECIFICATION: 'Specification', RESURRECTION: 'Resurrection',
  TESTING: 'Testing', REPAIR: 'Repair', VALIDATION: 'Validation', AUDIT: 'Audit',
}
