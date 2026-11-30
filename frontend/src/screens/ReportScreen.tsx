import { Badge, Empty, ErrorBox, Loading, Mono, Panel, SeededBanner } from '../components/ui'
import { MetricCell } from '../components/MetricCell'
import { IterationChart } from '../components/Bars'
import { BenchmarksPanel } from '../components/Benchmarks'
import { RunSelect, useRunPicker } from './Ghost'
import { useReport } from './RepairConsole'
import { useStore } from '../store'
import { prettyKey } from '../lib/format'

export function ReportScreen() {
  const { runs, runsError } = useStore()
  const { finished, runId, setRunId } = useRunPicker()
  const { report, err, loading } = useReport(runId)
  const scalar = report ? Object.entries(report.metrics).filter(([, v]) => !(typeof v === 'object' && v !== null)) : []
  const det = report?.metrics.determinism as Record<string, unknown> | null | undefined

  return (
    <div className="space-y-4">
      {runsError && <ErrorBox>{runsError}</ErrorBox>}
      {!runs && !runsError && <Loading />}
      {runs && finished.length === 0 && <Empty>No finished runs. Start a run in the Resurrection Chamber.</Empty>}
      {finished.length > 0 && <Panel title="Resurrection report" id="rep"><RunSelect finished={finished} runId={runId} setRunId={setRunId} /></Panel>}
      {loading && <Loading label="Loading report" />}
      {err && <ErrorBox title="Report unavailable">{err}</ErrorBox>}
      {report && runId && (
        <>
          {report.seeded_scenario && <SeededBanner text={report.seeded_scenario.disclosure} />}
          <Panel title={`${report.program.title} · run ${report.run.id}`} id="status"
            right={<span className="flex gap-2">
              <a className="btn btn-phos" href={`/api/runs/${runId}/report`} download>Download JSON</a>
              <a className="btn btn-phos" href={`/api/runs/${runId}/report.md`} download={`necro-report-${runId}.md`}>Download Markdown</a>
            </span>}>
            <p className={`text-xl ${report.status.outcome === 'VALIDATED' ? 'text-phos-dim' : 'text-amber'}`} data-testid="status-label">{report.status.label}</p>
            <p className="text-ink-dim mt-1">Claim scope: {report.status.claim}</p>
            {report.status.reason && <p className="mt-1">Reason: {report.status.reason}</p>}
            <p className="text-[11px] text-ink-dim mt-2">mode {report.run.mode} · sandbox {report.run.sandbox ?? '—'} · dev seed {report.run.seeds.dev} · held-out seed {report.run.seeds.heldout} · COBOL sha256 <Mono>{report.program.source_sha256.slice(0, 16)}…</Mono> · legacy immutability {report.program.legacy_immutable_verified ? 'checked' : 'not checked'}</p>
            {report.run.sandbox !== 'docker' && <p className="text-amber-dim text-[11px] mt-1">Executed in the {report.run.sandbox ?? 'unknown'} sandbox, which is weaker than Docker isolation.</p>}
          </Panel>

          <Panel title="Metrics (from execution artifacts)" id="metrics">
            <div className="grid grid-cols-[repeat(auto-fill,minmax(210px,1fr))] gap-2" data-testid="metrics-grid">
              {scalar.map(([k, v]) => <MetricCell key={k} name={k} value={v} />)}
            </div>
            {det && <p className="mt-2 text-ink-dim">Determinism: {Object.entries(det).map(([k, v]) => `${prettyKey(k)} ${String(v)}`).join(' · ')}</p>}
            {report.metrics.metamorphic_relations && report.metrics.metamorphic_relations.length > 0 && (
              <table className="tbl mt-3"><thead><tr><th>Metamorphic relation</th><th>Applicable</th><th>Violations (modern)</th></tr></thead>
                <tbody>{report.metrics.metamorphic_relations.map((m) => <tr key={m.id}><td>{m.id}</td><td>{m.applicable}</td><td>{m.violations_modern}</td></tr>)}</tbody></table>)}
          </Panel>

          <div className="grid lg:grid-cols-2 gap-4">
            <Panel title="Iteration timeline: mismatches per iteration" id="timeline">
              <IterationChart points={report.iterations} />
              <table className="tbl mt-2"><thead><tr><th>Iter</th><th>Cases</th><th>Mismatches</th><th>Clusters</th><th>Regression fail/total</th><th>Result</th></tr></thead>
                <tbody>{report.iterations.map((i) => <tr key={i.iteration}><td>{i.iteration}</td><td>{i.n_cases.toLocaleString('en-US')}</td><td>{i.n_mismatches}</td><td>{i.n_clusters}</td><td>{i.regression_failures}/{i.regression_cases}</td><td>{i.passed ? 'passed' : 'failed'}</td></tr>)}</tbody></table>
            </Panel>
            <Panel title="Held-out result" id="heldout">
              {report.heldout ? (
                <div data-testid="heldout">
                  <p><Badge tone={report.heldout.passed ? 'green' : 'red'}>{report.heldout.passed ? 'passed' : 'failed'}</Badge> {report.heldout.n_cases.toLocaleString('en-US')} cases, {report.heldout.n_mismatches} mismatches, seed {report.heldout.seed}</p>
                  <p className="text-ink-dim mt-1">{report.heldout.note}</p>
                </div>) : <Empty>The held-out suite was not run for this outcome.</Empty>}
            </Panel>
          </div>

          <div className="grid lg:grid-cols-2 gap-4">
            <Panel title={`Detected defects (${report.defects_detected.length})`} id="det">
              {report.defects_detected.length === 0 ? <Empty>None detected.</Empty> : <ul className="space-y-1">{report.defects_detected.map((d) => (
                <li key={d.cluster}><Badge tone="amber">{d.category}</Badge> {d.failing_cases} failing case(s) in {d.diff_fields.join(', ')}{d.minimized_counterexample && <> · <Mono>{d.minimized_counterexample.line}</Mono></>}</li>))}</ul>}
            </Panel>
            <Panel title={`Repairs (${report.repairs.length})`} id="rep2">
              {report.repairs.length === 0 ? <Empty>No repairs.</Empty> : <ul className="space-y-1">{report.repairs.map((r) => (
                <li key={r.iteration}>iteration {r.iteration}: clusters {r.clusters_before} → {r.clusters_after ?? '—'}, mismatches {r.mismatches_before} → {r.mismatches_after ?? '—'} <Badge tone={r.replayed ? 'violet' : 'green'}>{r.replayed ? 'recorded response' : 'live LLM'}</Badge></li>))}</ul>}
            </Panel>
          </div>

          <Panel title="Unresolved discrepancies" id="unres">
            {report.unresolved.length === 0 ? <Empty>None recorded.</Empty> : <ul>{report.unresolved.map((u, i) => <li key={i}><Mono>{JSON.stringify(u.cluster)}</Mono></li>)}</ul>}
          </Panel>

          <div className="grid lg:grid-cols-2 gap-4">
            <Panel title="Assumptions" id="assump">{report.assumptions.length ? <ul className="list-disc pl-5">{report.assumptions.map((a, i) => <li key={i}>{a}</li>)}</ul> : <Empty>None recorded.</Empty>}</Panel>
            <Panel title="Limitations" id="limits"><ul className="list-disc pl-5">{report.limitations.map((a, i) => <li key={i}>{a}</li>)}</ul></Panel>
          </div>
          <Panel title="Reproduction" id="repro"><p>Command: <Mono>{report.reproduction.command}</Mono> · executions {report.reproduction.exec_records_summary.n} on {report.reproduction.exec_records_summary.backends.join(', ') || '—'}</p></Panel>
        </>
      )}
      <BenchmarksPanel />
    </div>
  )
}
