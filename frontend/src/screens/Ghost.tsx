import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, errMsg } from '../api'
import { useStore } from '../store'
import { GhostCanvas, STATUS_COLOR, STATUS_LABEL } from '../components/GhostCanvas'
import { HBars } from '../components/Bars'
import { Badge, Empty, ErrorBox, Loading, Mono, Panel } from '../components/ui'
import type { GhostView } from '../types'
import type { Row } from '../lib/ghost'

export function useRunPicker() {
  const { runs, activeRunId } = useStore()
  const finished = useMemo(() => (runs ?? []).filter((r) => r.finished_at), [runs])
  const [runId, setRunId] = useState<string | null>(null)
  useEffect(() => {
    if (runId && finished.some((r) => r.id === runId)) return
    setRunId(activeRunId && finished.some((r) => r.id === activeRunId) ? activeRunId : finished[0]?.id ?? null)
  }, [finished, activeRunId, runId])
  useEffect(() => { if (activeRunId && finished.some((r) => r.id === activeRunId)) setRunId(activeRunId) }, [activeRunId, finished])
  return { finished, runId, setRunId }
}

export function RunSelect({ finished, runId, setRunId }: { finished: ReturnType<typeof useRunPicker>['finished']; runId: string | null; setRunId: (s: string) => void }) {
  return (
    <label className="block"><span className="label">Run</span>
      <select className="input mt-1" value={runId ?? ''} onChange={(e) => setRunId(e.target.value)} aria-label="Run">
        {finished.map((r) => <option key={r.id} value={r.id}>{r.id} · {r.program_id} · {r.mode} · {r.status}</option>)}
      </select></label>
  )
}

const ORIGINS = ['boundary', 'sweep', 'relational', 'random', 'regression']

export function Ghost() {
  const { runs, runsError } = useStore()
  const { finished, runId, setRunId } = useRunPicker()
  const [artifacts, setArtifacts] = useState<string[]>([])
  const [which, setWhich] = useState<string>('validation_0')
  const [view, setView] = useState<GhostView | null>(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [origins, setOrigins] = useState<Record<string, boolean>>({})
  const [statuses, setStatuses] = useState<Record<number, boolean>>({ 0: true, 1: true, 2: true })
  const [col, setCol] = useState('')
  const [colVal, setColVal] = useState('')
  const [sel, setSel] = useState<number | null>(null)

  useEffect(() => {
    if (!runId) return
    let alive = true
    api.run(runId).then((d) => {
      if (!alive) return
      const v = d.artifacts.filter((a) => /^validation_(\d+|heldout)$/.test(a)).sort()
      setArtifacts(v)
      setWhich((w) => (v.includes(w) ? w : v[0] ?? ''))
    }).catch((e) => alive && setErr(errMsg(e)))
    return () => { alive = false }
  }, [runId])

  useEffect(() => {
    if (!runId || !which) { setView(null); setLoading(false); return }
    let alive = true
    setLoading(true); setErr(null); setSel(null)
    const n = which.replace('validation_', '')
    api.ghost(runId, n === 'heldout' ? 'heldout' : Number(n))
      .then((v) => { if (alive) { setView(v); setOrigins(Object.fromEntries(Object.keys(v.suite.by_origin).map((o) => [o, true]))); setCol(''); setColVal('') } })
      .catch((e) => { if (alive) { setErr(errMsg(e)); setView(null) } })
      .finally(() => alive && setLoading(false))
    return () => { alive = false }
  }, [runId, which])

  const colIdx = view ? view.columns.indexOf(col) : -1
  const distinct = useMemo(() => {
    if (!view || colIdx < 0) return []
    const s = new Set<string>()
    for (const r of view.rows) { s.add(String(r[colIdx])); if (s.size > 40) return null }
    return [...s].sort()
  }, [view, colIdx])

  const visible = useCallback((r: Row) => {
    if (origins[String(r[0])] === false) return false
    if (!statuses[Number(r[1])]) return false
    if (colIdx >= 0 && colVal !== '' && String(r[colIdx]) !== colVal) return false
    return true
  }, [origins, statuses, colIdx, colVal])

  const counts = useMemo(() => {
    const c: Record<number, number> = {}
    view?.rows.forEach((r) => { c[Number(r[1])] = (c[Number(r[1])] ?? 0) + 1 })
    return c
  }, [view])
  const flagged = useMemo(() => (view ? view.rows.map((r, i) => [r, i] as const).filter(([r]) => Number(r[1]) !== 0) : []), [view])
  const selRow = view && sel !== null ? view.rows[sel] : null
  const selCluster = selRow && view && selRow[2] !== null && selRow[2] !== undefined ? view.clusters.find((c) => c.id === Number(selRow[2])) : undefined
  const selCe = selCluster && view ? view.counterexamples.filter((c) => (c.cluster ?? -1) === selCluster.id || c.diff_fields.join() === selCluster.diff_fields.join()) : []

  if (runsError) return <ErrorBox>{runsError}</ErrorBox>
  if (!runs) return <Loading />
  if (!finished.length) return <Empty>No finished runs. Start a run in the Resurrection Chamber.</Empty>

  return (
    <div className="space-y-4">
      <Panel title="Ghost detector" id="ghost-sel">
        <div className="grid md:grid-cols-2 gap-3">
          <RunSelect finished={finished} runId={runId} setRunId={setRunId} />
          <label className="block"><span className="label">Validation artifact (iteration)</span>
            <select className="input mt-1" value={which} onChange={(e) => setWhich(e.target.value)} aria-label="Iteration">
              {artifacts.length === 0 && <option value="">none</option>}
              {artifacts.map((a) => <option key={a} value={a}>{a === 'validation_heldout' ? 'held-out suite' : `iteration ${a.replace('validation_', '')}`}</option>)}
            </select></label>
        </div>
      </Panel>
      {err && <ErrorBox>{err}</ErrorBox>}
      {loading && <Loading label="Loading test cases" />}
      {!loading && runId && artifacts.length === 0 && !err && (
        <p className="text-ink-dim italic text-center py-6">This run has no validation artifacts (it ended before testing). Select another run.</p>
      )}
      {view && !loading && (
        <>
          <Panel title={`${view.n_cases.toLocaleString('en-US')} cases · ${view.n_mismatches} mismatches · ${view.passed ? 'suite passed' : 'suite failed'}`} id="field"
            right={<span className="text-[11px] text-ink-dim">seed {view.suite.seed}</span>}>
            <div className="flex flex-wrap gap-x-5 gap-y-2 mb-3" role="group" aria-label="Filters">
              <div className="flex flex-wrap gap-2 items-center"><span className="label">origin</span>
                {Object.keys(view.suite.by_origin).concat(ORIGINS.filter((o) => !(o in view.suite.by_origin) && view.rows.some((r) => r[0] === o))).map((o) => (
                  <label key={o} className="flex items-center gap-1 cursor-pointer"><input type="checkbox" checked={origins[o] !== false} onChange={(e) => setOrigins({ ...origins, [o]: e.target.checked })} />{o}</label>
                ))}</div>
              <div className="flex flex-wrap gap-2 items-center"><span className="label">status</span>
                {[0, 1, 2].map((s) => (
                  <label key={s} className="flex items-center gap-1 cursor-pointer"><input type="checkbox" checked={statuses[s]} onChange={(e) => setStatuses({ ...statuses, [s]: e.target.checked })} />
                    <span style={{ color: s === 0 ? '#5fd583' : STATUS_COLOR[s] }}>■</span>{STATUS_LABEL[s]} ({(counts[s] ?? 0).toLocaleString('en-US')})</label>
                ))}</div>
              <div className="flex flex-wrap gap-2 items-center"><span className="label">field</span>
                <select className="input !w-auto" aria-label="Filter column" value={col} onChange={(e) => { setCol(e.target.value); setColVal('') }}>
                  <option value="">any</option>{view.columns.slice(3).map((c) => <option key={c} value={c}>{c}</option>)}</select>
                {col && distinct && (
                  <select className="input !w-auto" aria-label="Filter value" value={colVal} onChange={(e) => setColVal(e.target.value)}>
                    <option value="">all values</option>{distinct.map((v) => <option key={v} value={v}>{v === '' ? '(empty)' : v}</option>)}</select>)}
                {col && !distinct && <input className="input !w-40" placeholder="exact value" aria-label="Filter value" value={colVal} onChange={(e) => setColVal(e.target.value)} />}
              </div>
            </div>
            <GhostCanvas rows={view.rows} columns={view.columns} visible={visible} onSelect={setSel} selected={sel} />
            {selRow && (
              <div className="mt-3 border border-amber/50 p-2 bg-black/40" data-testid="selected-case">
                <div className="flex gap-2 items-center"><Badge tone={Number(selRow[1]) === 0 ? 'green' : Number(selRow[1]) === 1 ? 'amber' : 'violet'}>{STATUS_LABEL[Number(selRow[1])]}</Badge><span>origin {String(selRow[0])}</span></div>
                <div className="mt-1">{view.columns.slice(3).map((c, i) => <span key={c} className="mr-3"><span className="text-ink-dim">{c}=</span>{JSON.stringify(String(selRow[i + 3]))}</span>)}</div>
                {selCluster && (
                  <div className="mt-2">
                    <b className="text-amber">Cluster {selCluster.id}</b>: {selCluster.category}, {selCluster.size} failing case(s), differing fields {selCluster.diff_fields.join(', ')}; example <Mono>{selCluster.example_line}</Mono>
                    {selCe.map((c, i) => <div key={i} className="text-ink-dim">minimized <Mono>{c.line}</Mono>: legacy <Mono>{c.legacy_line}</Mono> vs modern <Mono>{c.modern_line}</Mono></div>)}
                  </div>
                )}
                {Number(selRow[1]) !== 0 && !selCluster && <p className="text-ink-dim mt-1">No cluster id recorded for this case.</p>}
              </div>
            )}
          </Panel>

          <Panel title="Flagged cases (keyboard list)" id="flagged">
            {flagged.length === 0 ? <Empty>No mismatches or invariant violations in this artifact.</Empty> : (
              <ul className="max-h-40 overflow-auto flex flex-wrap gap-1">
                {flagged.slice(0, 300).map(([r, i]) => (
                  <li key={i}><button className="btn btn-quiet !py-0.5 normal-case" onClick={() => setSel(i)} aria-label={`Select ${STATUS_LABEL[Number(r[1])]} case ${i}`}>#{i} {String(r[0])}{r[2] !== null ? ` c${r[2]}` : ''}</button></li>
                ))}
                {flagged.length > 300 && <li className="text-ink-dim">… {flagged.length - 300} more (use filters)</li>}
              </ul>
            )}
          </Panel>

          <div className="grid lg:grid-cols-2 gap-4">
            <Panel title="Mismatch categories" id="cats">
              {Object.keys(view.mismatch_categories).length === 0 ? <Empty>None.</Empty> : (
                <HBars ariaLabel="Mismatch categories" data={Object.entries(view.mismatch_categories).map(([label, value]) => ({ label, value, color: '#ff7a3c' }))} />)}
              <h3 className="label mt-3 mb-1">Clusters</h3>
              {view.clusters.length === 0 ? <p className="text-ink-dim">No clusters.</p> : (
                <table className="tbl"><thead><tr><th>ID</th><th>Category</th><th>Size</th><th>Diff fields</th><th>Example</th></tr></thead>
                  <tbody>{view.clusters.map((c) => <tr key={c.id}><td>{c.id}</td><td>{c.category}</td><td>{c.size}</td><td>{c.diff_fields.join(', ')}</td><td><Mono>{c.example_line}</Mono></td></tr>)}</tbody></table>)}
            </Panel>
            <Panel title="Metamorphic relations" id="meta">
              {view.metamorphic.length === 0 ? <Empty>None for this program.</Empty> : (
                <table className="tbl"><thead><tr><th>ID</th><th>Description</th><th>Applicable</th><th>Violations (modern)</th><th>Violations (COBOL)</th></tr></thead>
                  <tbody>{view.metamorphic.map((m) => (
                    <tr key={m.id}><td>{m.id}</td><td>{m.description ?? '—'}</td><td>{m.applicable}</td>
                      <td className={m.violations_modern ? 'text-[#ff9a86]' : 'text-phos-dim'}>{m.violations_modern}</td><td>{m.violations_legacy ?? '—'}</td></tr>))}</tbody></table>)}
            </Panel>
          </div>

          <Panel title="Business invariants" id="inv">
            {view.invariants.length === 0 ? <Empty>No invariants defined for this program.</Empty> : (
              <div className="overflow-x-auto"><table className="tbl" data-testid="invariants-table">
                <thead><tr><th>ID</th><th>Description</th><th>Applicable (modern)</th><th>Violated by modern</th><th>Applicable (COBOL)</th><th>Violated by COBOL reference</th></tr></thead>
                <tbody>{view.invariants.map((i) => (
                  <tr key={i.id}><td>{i.id}</td><td>{i.description}</td><td>{i.applicable_modern}</td>
                    <td className={i.violated_modern ? 'text-[#ff9a86] font-bold' : 'text-phos-dim'}>{i.violated_modern}</td>
                    <td>{i.applicable_legacy}</td><td className={i.violated_legacy ? 'text-[#ff9a86] font-bold' : ''}>{i.violated_legacy}</td></tr>))}</tbody></table></div>)}
          </Panel>

          <Panel title="Minimized counterexamples" id="ces">
            {view.counterexamples.length === 0 ? <Empty>No counterexamples in this artifact.</Empty> : (
              <div className="overflow-x-auto"><table className="tbl">
                <thead><tr><th>Original → minimized</th><th>Shrink steps</th><th>Candidates run</th><th>Complexity</th><th>COBOL</th><th>Modern</th><th>Diff fields</th></tr></thead>
                <tbody>{view.counterexamples.map((c, i) => (
                  <tr key={i}><td><Mono>{c.original_line}</Mono><br />→ <Mono>{c.line}</Mono></td><td>{c.shrink_steps}</td><td>{c.shrink_candidates_run}</td>
                    <td>{c.original_complexity} → {c.final_complexity}</td>
                    <td className="text-amber"><Mono>{c.legacy_line}</Mono></td><td className="text-[#ff9a86]"><Mono>{c.modern_line}</Mono>{c.error && <div>{c.error}</div>}</td><td>{c.diff_fields.join(', ')}</td></tr>))}</tbody></table></div>)}
          </Panel>
        </>
      )}
    </div>
  )
}
