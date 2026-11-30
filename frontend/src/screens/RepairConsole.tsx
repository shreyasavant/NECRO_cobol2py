import { useEffect, useState } from 'react'
import { api, errMsg } from '../api'
import { RunSelect, useRunPicker } from './Ghost'
import { DiffView } from '../components/DiffView'
import { Badge, Empty, ErrorBox, Loading, Mono, Panel, SeededBanner } from '../components/ui'
import { useStore } from '../store'
import type { Report } from '../types'

export function useReport(runId: string | null) {
  const [report, setReport] = useState<Report | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  useEffect(() => {
    if (!runId) return
    let alive = true
    setLoading(true); setErr(null); setReport(null)
    api.report(runId).then((r) => alive && setReport(r)).catch((e) => alive && setErr(errMsg(e))).finally(() => alive && setLoading(false))
    return () => { alive = false }
  }, [runId])
  return { report, err, loading }
}

export function RepairConsole() {
  const { runs, runsError } = useStore()
  const { finished, runId, setRunId } = useRunPicker()
  const { report, err, loading } = useReport(runId)
  const [open, setOpen] = useState<Record<number, boolean>>({})

  if (runsError) return <ErrorBox>{runsError}</ErrorBox>
  if (!runs) return <Loading />
  if (!finished.length) return <Empty>No finished runs. Start a run in the Resurrection Chamber.</Empty>

  return (
    <div className="space-y-4">
      <Panel title="Repair console" id="rc"><RunSelect finished={finished} runId={runId} setRunId={setRunId} /></Panel>
      {loading && <Loading label="Loading report" />}
      {err && <ErrorBox title="Report unavailable">{err}</ErrorBox>}
      {report && (
        <>
          {report.seeded_scenario && <SeededBanner text={report.seeded_scenario.disclosure} />}
          <Panel title="Discovered defects (first testing iteration)" id="defects">
            {report.defects_detected.length === 0 ? <Empty>No defects were detected in the first iteration.</Empty> : (
              <div className="space-y-3">{report.defects_detected.map((d) => (
                <div key={d.cluster} className="border border-line p-2 bg-black/30">
                  <div className="flex flex-wrap gap-2 items-center"><Badge tone="amber">cluster {d.cluster}</Badge><Badge>{d.category}</Badge><span>{d.failing_cases} failing case(s) · fields {d.diff_fields.join(', ')}</span></div>
                  {d.minimized_counterexample && (
                    <dl className="mt-2 grid sm:grid-cols-[auto_1fr] gap-x-3 gap-y-1">
                      <dt className="label">input</dt><dd><Mono>{JSON.stringify(d.minimized_counterexample.input)}</Mono> <span className="text-ink-dim">record</span> <Mono>{d.minimized_counterexample.line}</Mono></dd>
                      <dt className="label">expected (COBOL)</dt><dd className="text-amber"><Mono>{JSON.stringify(d.minimized_counterexample.legacy)}</Mono></dd>
                      <dt className="label">actual (modern)</dt><dd className="text-[#ff9a86]"><Mono>{JSON.stringify(d.minimized_counterexample.modern)}</Mono></dd>
                    </dl>)}
                </div>))}</div>)}
          </Panel>

          <Panel title={`Repairs (${report.repairs.length})`} id="repairs">
            {report.repairs.length === 0 ? <Empty>No repair was attempted in this run.</Empty> : (
              <div className="space-y-4">{report.repairs.map((r) => {
                const it = report.iterations.find((i) => i.iteration === r.iteration)
                const worse = r.mismatches_after !== null && r.mismatches_after > r.mismatches_before
                return (
                  <article key={r.iteration} className="border border-line p-3" aria-label={`Repair iteration ${r.iteration}`} data-testid="repair-card">
                    <div className="flex flex-wrap gap-2 items-center">
                      <b className="text-amber">Repair iteration {r.iteration}</b>
                      <Badge tone={r.replayed ? 'violet' : 'green'} title={r.replayed ? 'Response replayed from a recording; no live LLM call was made.' : 'Live LLM response.'}>{r.replayed ? 'recorded response' : 'live LLM'}</Badge>
                      {r.passed_after === true && <Badge tone="green">dev suite passed after</Badge>}
                    </div>
                    <dl className="grid sm:grid-cols-[auto_1fr] gap-x-4 gap-y-1 mt-2">
                      <dt className="label">clusters</dt><dd>{r.clusters_before} → {r.clusters_after ?? '—'}</dd>
                      <dt className="label">mismatches</dt><dd>{r.mismatches_before} → {r.mismatches_after ?? '—'}{worse && <span className="text-[#ff9a86]"> (increased; later iterations kept repairing)</span>}</dd>
                      <dt className="label">regression</dt><dd>{it ? `${it.regression_cases} regression case(s) re-run, ${it.regression_failures} failing (iteration ${it.iteration})` : '—'}</dd>
                      <dt className="label">root cause (agent text, not evidence)</dt><dd className="whitespace-pre-wrap">{r.root_cause}</dd>
                    </dl>
                    {r.counterexamples.length > 0 && (
                      <details className="mt-2"><summary className="cursor-pointer text-ink-dim">Failing inputs shown to the repair agent ({r.counterexamples.length})</summary>
                        <ul className="mt-1">{r.counterexamples.map((c, i) => <li key={i}><Mono>{c.line}</Mono> COBOL <Mono>{c.legacy_line}</Mono> modern <Mono>{c.modern_line}</Mono></li>)}</ul></details>)}
                    <div className="mt-2">
                      <button className="btn btn-quiet" aria-expanded={open[r.iteration] !== false} onClick={() => setOpen({ ...open, [r.iteration]: open[r.iteration] === false })}>{open[r.iteration] === false ? 'Show diff' : 'Hide diff'}</button>
                      {open[r.iteration] !== false && <div className="mt-2"><DiffView diff={r.diff} /></div>}
                    </div>
                  </article>)
              })}</div>)}
          </Panel>
        </>
      )}
    </div>
  )
}
