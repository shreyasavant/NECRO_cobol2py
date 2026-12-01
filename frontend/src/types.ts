// Types mirror the backend REST responses (backend/necro/api/app.py, reports/builder.py).

export interface Health {
  status: string
  sandbox: 'docker' | 'local' | string
  docker_image_available: boolean
  cobc: string | null
  sandbox_note: string
}

export interface ProgramSummary {
  id: string
  title: string
  description: string
  bundled: boolean
  source_sha256: string
  record_width: { input: number; output: number } | null
  contract_error: string | null
  has_invariants: boolean
  has_reference_modern: boolean
  has_seeded_scenario: boolean
  n_defects: number
}

export interface FieldDef {
  name: string
  kind: 'alnum' | 'numeric' | string
  offset: number
  length: number
  digits: number
  scale: number
  signed: boolean
  pic: string
  line: number
  max: string | null
  values: string[]
}

export interface Rule {
  id: string
  paragraph: string
  kind: string
  text: string
  line: number
  fields: string[]
  literals: string[]
}

export interface Spec {
  program_id: string
  source_sha256: string
  io_contract: {
    input: { group: string; width: number; fields: FieldDef[] }
    output: { group: string; width: number; fields: FieldDef[] }
    api_keys: { input: Record<string, string>; output: Record<string, string> }
  }
  operations: unknown
  reject_codes: string[]
  paragraphs: { name: string; line: number; end_line: number }[]
  rules: Rule[]
  boundary_literals: string[]
  rounded_fraction_literals: string[]
  invariants: { id: string; description: string }[]
  metamorphic_relations: { id: string; description: string }[]
  limitations?: string[]
}

export interface SeededInfo {
  label: string
  disclosure: string
  injected_defects: string[]
}

export interface ProgramDetail extends ProgramSummary {
  source: string
  spec: Spec
  defects: { id: string; category: string; title: string; description: string }[]
  seeded: SeededInfo | null
}

export interface Contract {
  endpoint: string
  request: JsonSchema
  response: JsonSchema
  notes: string[]
}
export interface JsonSchema {
  title?: string
  required?: string[]
  properties: Record<string, { title?: string; type?: string; description?: string }>
}

export type RunMode = 'seeded' | 'reference' | 'kiro'

export interface RunSummary {
  id: string
  program_id: string
  mode: RunMode | string
  status: string
  config: Record<string, unknown>
  created_at: number
  finished_at: number | null
  summary: { outcome?: string; reason?: string; iterations?: number; repairs?: number; wall_seconds?: number } | null
}
export interface RunDetail extends RunSummary {
  artifacts: string[]
}

export interface NecroEvent {
  seq: number
  ts: number
  agent: string
  type: string
  payload: Record<string, unknown>
}

export type StageName = 'LEGACY' | 'ARCHAEOLOGY' | 'SPECIFICATION' | 'RESURRECTION' | 'TESTING' | 'REPAIR' | 'VALIDATION' | 'AUDIT'

export interface ExecResult {
  input_line: string
  legacy: { line: string; fields: Record<string, string> }
  modern: { line: string; error: string | null; fields: Record<string, string> }
  match: boolean
  mismatch: { diff_fields?: string[]; [k: string]: unknown } | null
  implementation: string
  sandbox: string
}

export interface Counterexample {
  line: string
  input: Record<string, string>
  legacy_line: string
  legacy: Record<string, string>
  modern: Record<string, string>
  modern_line: string
  error: string | null
  diff_fields: string[]
  category: string
  origin: string
  original_line: string
  shrink_steps: number
  shrink_candidates_run: number
  original_complexity: number
  final_complexity: number
  cluster_size: number
  cluster?: number
}

export interface Cluster {
  id: number
  size: number
  category: string
  diff_fields: string[]
  example_line: string
}

export interface InvariantRow {
  id: string
  description: string
  applicable_legacy: number
  violated_legacy: number
  applicable_modern: number
  violated_modern: number
  example: unknown
}
export interface MetamorphicRow {
  id: string
  description?: string
  applicable: number
  violations_modern: number
  violations_legacy?: number
  example?: unknown
}

export interface GhostView {
  columns: string[]
  rows: (string | number | null)[][]
  suite: { seed: number; n_cases: number; by_origin: Record<string, number> }
  clusters: Cluster[]
  counterexamples: Counterexample[]
  invariants: InvariantRow[]
  metamorphic: MetamorphicRow[]
  mismatch_categories: Record<string, number>
  n_cases: number
  n_mismatches: number
  passed: boolean
}

export interface IterationRecord {
  iteration: number
  impl_sha256: string
  n_cases: number
  n_mismatches: number
  passed: boolean
  n_clusters: number
  n_counterexamples: number
  regression_cases: number
  regression_failures: number
  seed: number
  wall_seconds: number
  mismatch_categories: Record<string, number>
}

export interface RepairRecord {
  iteration: number
  root_cause: string
  diff: string
  impl_sha256: string
  mismatches_before: number
  mismatches_after: number | null
  passed_after: boolean | null
  clusters_before: number
  clusters_after: number | null
  counterexamples: Counterexample[]
  replayed: boolean
}

export interface Report {
  schema: string
  generated_at: string
  program: { id: string; title: string; source_sha256: string; legacy_immutable_verified: boolean }
  run: { id: string; mode: string; seeds: { dev: number; heldout: number }; sandbox: string | null; wall_seconds: number }
  status: { outcome: string; label: string; reason: string; claim: string }
  seeded_scenario: { disclosure: string; injected_defects: string[] } | null
  metrics: Record<string, unknown> & { metamorphic_relations?: { id: string; applicable: number; violations_modern: number }[] }
  iterations: IterationRecord[]
  defects_detected: { cluster: number; category: string; failing_cases: number; diff_fields: string[]; minimized_counterexample: Counterexample | null }[]
  repairs: RepairRecord[]
  unresolved: { cluster: Cluster | number }[]
  heldout: { seed: number; n_cases: number; n_mismatches: number; passed: boolean; note: string } | null
  invariants: InvariantRow[]
  assumptions: string[]
  limitations: string[]
  reproduction: { command: string; config: Record<string, unknown>; reference_sha256: string; exec_records_summary: { n: number; backends: string[] } }
  llm_calls: { role: string; provider: string; model: string; replayed: boolean }[]
}

// ---- benchmarks (written by `make bench`)
export interface MutationBench {
  program: string
  generated_at?: string
  suite?: unknown
  summary: { total: number; killed: number; survived?: number; detection_rate: number | null; catalog_total?: number; catalog_killed?: number; auto_total?: number; auto_killed?: number }
  baseline_examples?: { killed: number; total: number; detection_rate: number | null }
  mutants: { id: string; source: 'catalog' | 'auto' | string; category: string; description: string; killed: boolean; n_mismatches: number; first_counterexample?: unknown }[]
}
export interface EvaluationBench {
  generated_at?: string
  notes?: string[]
  configs: { id: string; name: string; description: string }[]
  results: { program: string; defect_id: string; category: string; config: string; detected: boolean; heldout_mismatches: number | null; repaired: boolean; iterations: number | null }[]
  summary: Record<string, { detected_rate: number | null; heldout_pass_rate: number | null; repair_rate: number | null; mean_iterations: number | null }>
}
export type Benchmarks = Record<string, unknown>
