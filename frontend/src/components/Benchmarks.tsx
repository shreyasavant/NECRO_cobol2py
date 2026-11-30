import { useEffect, useState } from 'react'
import { api, errMsg } from '../api'
import { HBars } from './Bars'
import { Badge, Empty, ErrorBox, Loading, Panel } from './ui'
import { pct } from '../lib/format'
import type { Benchmarks as B, EvaluationBench, MutationBench } from '../types'

const isObj = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v)

export function pickBenchmarks(b: B): { mutation: MutationBench[]; evaluation: EvaluationBench | null } {
  const mutation = Object.entries(b).filter(([k, v]) => k.startsWith('mutation_') && isObj(v) && isObj(v.summary) && Array.isArray(v.mutants)).map(([, v]) => v as unknown as MutationBench)
  const ev = b['evaluation']
  const evaluation = isObj(ev) && Array.isArray(ev.configs) && isObj(ev.summary) ? (ev as unknown as EvaluationBench) : null
  return { mutation, evaluation }
}

const METRICS: { key: 'detected_rate' | 'heldout_pass_rate' | 'repair_rate'; label: string; color: string }[] = [
  { key: 'detected_rate', label: 'Defect detection rate', color: '#ffb000' },
  { key: 'heldout_pass_rate', label: 'Held-out pass rate', color: '#33ff66' },
  { key: 'repair_rate', label: 'Repair rate', color: '#6ec1ff' },
]

function MutationPanel({ m }: { m: MutationBench }) {
  const [filter, setFilter] = useState<'all' | 'killed' | 'survived'>('all')
  const rows = m.mutants.filter((x) => filter === 'all' || (filter === 'killed' ? x.killed : !x.killed))
  const s = m.summary
  return (
    <div className="space-y-2" data-testid={`mutation-${m.program}`}>
      <h3 className="text-amber">Mutation testing: {m.program} {m.generated_at && <span className="text-ink-dim text-[11px]">{m.generated_at}</span>}</h3>
      <p>
        {s.killed}/{s.total} mutants killed (detection rate {pct(s.detection_rate)})
        {s.catalog_total !== undefined && <> · catalog {s.catalog_killed ?? '—'}/{s.catalog_total}</>}
        {s.auto_total !== undefined && <> · auto {s.auto_killed ?? '—'}/{s.auto_total}</>}
        {m.baseline_examples && <> · baseline examples.json killed {m.baseline_examples.killed}/{m.baseline_examples.total} ({pct(m.baseline_examples.detection_rate)})</>}
      </p>
      <div role="group" aria-label="Mutant filter" className="flex gap-2">
        {(['all', 'killed', 'survived'] as const).map((f) => <button key={f} className={`btn ${filter === f ? '' : 'btn-quiet'}`} aria-pressed={filter === f} onClick={() => setFilter(f)}>{f}</button>)}
      </div>
      <div className="max-h-72 overflow-auto border border-line">
        <table className="tbl"><thead><tr><th>ID</th><th>Source</th><th>Category</th><th>Description</th><th>Result</th><th>Mismatches</th></tr></thead>
          <tbody>{rows.map((x) => (
            <tr key={x.id}><td>{x.id}</td><td>{x.source}</td><td>{x.category}</td><td>{x.description}</td>
              <td><Badge tone={x.killed ? 'green' : 'red'}>{x.killed ? 'killed' : 'survived'}</Badge></td><td>{x.n_mismatches}</td></tr>))}</tbody></table>
      </div>
    </div>
  )
}

export function BenchmarksPanel() {
  const [data, setData] = useState<B | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { let a = true; api.benchmarks().then((d) => a && setData(d)).catch((e) => a && setErr(errMsg(e))); return () => { a = false } }, [])
  if (err) return <Panel title="Benchmarks"><ErrorBox>{err}</ErrorBox></Panel>
  if (!data) return <Panel title="Benchmarks"><Loading /></Panel>
  const { mutation, evaluation } = pickBenchmarks(data)
  const none = mutation.length === 0 && !evaluation
  return (
    <Panel title="Benchmarks" id="bench">
      {none && <Empty>No benchmark results found. Run <code>make bench</code> to generate.</Empty>}
      {evaluation && (
        <div className="space-y-3 mb-6" data-testid="evaluation">
          <h3 className="text-amber">Configuration comparison {evaluation.generated_at && <span className="text-ink-dim text-[11px]">{evaluation.generated_at}</span>}</h3>
          <ul className="text-ink-dim">{evaluation.configs.map((c) => <li key={c.id}><b className="text-ink">{c.name}</b> ({c.id}): {c.description}</li>)}</ul>
          <div className="grid lg:grid-cols-3 gap-4">
            {METRICS.map((mt) => (
              <figure key={mt.key}>
                <figcaption className="label mb-1">{mt.label}</figcaption>
                <HBars ariaLabel={`${mt.label} by configuration`} max={1} format={(v) => pct(v)}
                  data={evaluation.configs.map((c) => ({ label: c.name, value: evaluation.summary[c.id]?.[mt.key] ?? null, color: mt.color }))} />
              </figure>))}
          </div>
          <table className="tbl"><thead><tr><th>Config</th><th>Detected</th><th>Held-out pass</th><th>Repaired</th><th>Mean iterations</th></tr></thead>
            <tbody>{evaluation.configs.map((c) => { const s = evaluation.summary[c.id]; return (
              <tr key={c.id}><td>{c.name}</td><td>{pct(s?.detected_rate)}</td><td>{pct(s?.heldout_pass_rate)}</td><td>{pct(s?.repair_rate)}</td><td>{s?.mean_iterations ?? '—'}</td></tr>) })}</tbody></table>
          {evaluation.notes && evaluation.notes.length > 0 && <ul className="list-disc pl-5 text-ink-dim">{evaluation.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>}
        </div>
      )}
      {mutation.map((m) => <MutationPanel key={m.program} m={m} />)}
      {!none && !evaluation && <p className="text-ink-dim mt-3">No <code>evaluation</code> result yet; run <code>make bench</code> to generate.</p>}
      {!none && mutation.length === 0 && <p className="text-ink-dim mt-3">No mutation results yet; run <code>make bench</code> to generate.</p>}
    </Panel>
  )
}
