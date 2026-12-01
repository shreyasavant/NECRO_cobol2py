import { useEffect, useState } from 'react'
import { api, errMsg } from '../api'
import { useStore } from '../store'
import { PipelineGraph } from '../components/PipelineGraph'
import { EventLog } from '../components/EventLog'
import { LoopIndicator } from '../components/LoopIndicator'
import { ContractView, SourceView, SpecView } from '../components/Archaeology'
import { Badge, Empty, ErrorBox, Loading, Panel, SeededBanner } from '../components/ui'
import type { Contract, RunMode } from '../types'

const MODE_HELP: Record<RunMode, string> = {
  seeded: 'SEEDED DEMONSTRATION SCENARIO: curated module with injected defects; recorded (replayed) repair responses.',
  reference: 'Curated reference module; validates the pipeline against a known-correct implementation.',
  kiro: 'LIVE KIRO: Kiro CLI headless generates and repairs the modern code. Requires LIVE_KIRO_ENABLED=true and a Kiro login on the server; otherwise the run fails with an explicit error.',
}

function UploadPanel() {
  const { refreshPrograms, setProgramId } = useStore()
  const [id, setId] = useState('')
  const [source, setSource] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  const submit = async () => {
    setBusy(true); setErr(null); setOk(null)
    try {
      const p = await api.upload(id, source)
      setOk(`Uploaded '${p.id}' (record widths in/out: ${p.record_width?.input}/${p.record_width?.output}).`)
      await refreshPrograms()
      setProgramId(p.id)
    } catch (e) { setErr(errMsg(e)) } finally { setBusy(false) }
  }
  return (
    <details className="panel">
      <summary className="px-3 py-2 cursor-pointer panel-title">Upload a COBOL program</summary>
      <div className="p-3 space-y-2">
        <label className="block"><span className="label">Program id (a-z, 0-9, _; starts with a letter)</span>
          <input className="input mt-1" value={id} onChange={(e) => setId(e.target.value)} placeholder="payroll" aria-label="Program id" /></label>
        <label className="block"><span className="label">COBOL source (max 64 KiB)</span>
          <textarea className="input mt-1 h-32" value={source} onChange={(e) => setSource(e.target.value)} aria-label="COBOL source" spellCheck={false} /></label>
        <div className="flex items-center gap-3">
          <button className="btn" disabled={busy || !id || !source} onClick={submit}>{busy ? 'Uploading…' : 'Upload'}</button>
          <input type="file" accept=".cbl,.cob,.txt" aria-label="Load COBOL file" className="text-[11px]"
            onChange={async (e) => { const f = e.target.files?.[0]; if (f) { setSource(await f.text()); if (!id) setId(f.name.replace(/\.[^.]+$/, '').toLowerCase().replace(/[^a-z0-9_]/g, '_')) } }} />
        </div>
        {err && <ErrorBox title="Rejected">{err}</ErrorBox>}
        {ok && <p className="text-phos-dim" role="status">{ok}</p>}
      </div>
    </details>
  )
}

export function Chamber() {
  const s = useStore()
  const { programs, programsError, programId, setProgramId, detail, detailError, detailLoading, runs, runsError, run } = s
  const [mode, setMode] = useState<RunMode>('seeded')
  const [highlight, setHighlight] = useState<number | null>(null)
  const [contract, setContract] = useState<Contract | null>(null)
  const [contractErr, setContractErr] = useState<string | null>(null)
  const [tab, setTab] = useState<'spec' | 'contract'>('spec')

  const selected = programs?.find((p) => p.id === programId)
  useEffect(() => {
    if (!programId) return
    let alive = true
    setContract(null); setContractErr(null)
    api.contract(programId).then((c) => alive && setContract(c)).catch((e) => alive && setContractErr(errMsg(e)))
    return () => { alive = false }
  }, [programId])

  const busy = run.status === 'connecting' || run.status === 'streaming'
  const modeDisabled = (m: RunMode) => (m === 'seeded' && selected && !selected.has_seeded_scenario) || (m === 'reference' && selected && !selected.has_reference_modern)
  const canStart = !!selected && !selected.contract_error && !busy && !modeDisabled(mode)

  return (
    <div className="space-y-4">
      <div className="grid lg:grid-cols-[1fr_1.4fr] gap-4">
        <Panel title="Resurrection chamber" id="chamber-ctl">
          {programsError && <ErrorBox>{programsError}</ErrorBox>}
          {!programs && !programsError && <Loading label="Loading programs" />}
          {programs && programs.length === 0 && <Empty>No programs registered.</Empty>}
          {programs && programs.length > 0 && (
            <div className="space-y-3">
              <label className="block"><span className="label">Legacy program</span>
                <select className="input mt-1" value={programId ?? ''} onChange={(e) => setProgramId(e.target.value)} aria-label="Program">
                  {programs.map((p) => <option key={p.id} value={p.id}>{p.title} ({p.id}){p.bundled ? '' : ' [uploaded]'}</option>)}
                </select></label>
              {selected && (
                <div className="text-ink-dim space-y-1">
                  <p>{selected.description}</p>
                  <p className="text-[11px]">sha256 {selected.source_sha256.slice(0, 16)}… · record width in/out {selected.record_width ? `${selected.record_width.input}/${selected.record_width.output}` : '—'} · {selected.n_defects} catalogued defects</p>
                  {selected.contract_error && <ErrorBox title="Contract error">{selected.contract_error}</ErrorBox>}
                </div>
              )}
              <fieldset>
                <legend className="label mb-1">Run mode</legend>
                <div className="space-y-1">
                  {(['seeded', 'reference', 'kiro'] as RunMode[]).map((m) => (
                    <label key={m} className={`flex items-start gap-2 ${modeDisabled(m) ? 'opacity-40' : 'cursor-pointer'}`} title={modeDisabled(m) ? 'Not available for this program' : MODE_HELP[m]}>
                      <input type="radio" name="mode" value={m} checked={mode === m} disabled={!!modeDisabled(m)} onChange={() => setMode(m)} className="mt-1" />
                      <span><b className={m === 'seeded' ? 'text-amber' : ''}>{m === 'seeded' ? 'seeded (SEEDED DEMONSTRATION SCENARIO)' : m}</b><br /><span className="text-ink-dim text-[11.5px]">{MODE_HELP[m]}</span></span>
                    </label>
                  ))}
                </div>
              </fieldset>
              {mode === 'seeded' && detail?.seeded && <SeededBanner label={detail.seeded.label} text={detail.seeded.disclosure} />}
              {mode === 'seeded' && detailLoading && <Loading label="Loading disclosure" />}
              <div className="flex flex-wrap items-center gap-3">
                <button className="btn" disabled={!canStart} onClick={() => void s.startRun(mode)} aria-label="Start run">{busy ? 'Run in progress…' : 'Start run'}</button>
                {run.runId && <span className="text-ink-dim text-[11px]">run <code>{run.runId}</code></span>}
              </div>
              {run.status === 'error' && run.error && <ErrorBox title="Run failed to start / stream">{run.error}</ErrorBox>}
            </div>
          )}
        </Panel>
        <div className="space-y-4">
          <Panel title="Past runs" id="past-runs">
            {runsError && <ErrorBox>{runsError}</ErrorBox>}
            {!runs && !runsError && <Loading />}
            {runs && runs.length === 0 && <Empty>No persisted runs yet.</Empty>}
            {runs && runs.length > 0 && (
              <div className="max-h-40 overflow-auto">
                <table className="tbl"><thead><tr><th>Run</th><th>Program</th><th>Mode</th><th>Status</th><th /></tr></thead>
                  <tbody>{runs.map((r) => (
                    <tr key={r.id} className={run.runId === r.id ? 'bg-amber/10' : ''}>
                      <td>{r.id}</td><td>{r.program_id}</td><td>{r.mode}</td>
                      <td><Badge tone={r.status === 'VALIDATED' ? 'green' : r.status === 'ERROR' ? 'red' : 'amber'}>{r.status}</Badge></td>
                      <td><button className="btn btn-quiet !py-0.5" onClick={() => void s.loadRun(r.id)} aria-label={`Load run ${r.id}`}>Replay</button></td>
                    </tr>))}</tbody></table>
              </div>
            )}
          </Panel>
          <UploadPanel />
        </div>
      </div>

      <Panel title="Pipeline" id="pipeline" right={<span className="text-[11px] text-ink-dim">{run.status}</span>}>
        <PipelineGraph pipeline={run.pipeline} />
        {run.pipeline.finished && (
          <p className="mt-2" role="status" data-testid="run-outcome">Run finished: <Badge tone={run.pipeline.finished.outcome === 'VALIDATED' ? 'green' : 'amber'}>{run.pipeline.finished.outcome}</Badge> {run.pipeline.finished.reason}</p>
        )}
        {run.pipeline.errors.map((e, i) => <ErrorBox key={i} title="Pipeline error">{e}</ErrorBox>)}
      </Panel>

      <div className="grid lg:grid-cols-2 gap-4">
        <Panel title="Testing ⇄ repair loop (mismatches per iteration)" id="loop"><LoopIndicator loop={run.pipeline.loop} /></Panel>
        <Panel title="Event log (persisted events)" id="events"><EventLog events={run.events} status={run.status} /></Panel>
      </div>

      <Panel title={`Archaeology${detail ? `: ${detail.id}` : ''}`} id="archaeology">
        {detailLoading && <Loading />}
        {detailError && <ErrorBox title="Cannot analyse program">{detailError}</ErrorBox>}
        {detail && (
          <div className="grid xl:grid-cols-[1fr_1.2fr] gap-4">
            <div><h3 className="label mb-1">Legacy source</h3><SourceView source={detail.source} highlight={highlight} /></div>
            <div>
              <div role="tablist" className="flex gap-2 mb-2">
                {(['spec', 'contract'] as const).map((t) => (
                  <button key={t} role="tab" aria-selected={tab === t} className={`btn ${tab === t ? '' : 'btn-quiet'}`} onClick={() => setTab(t)}>{t === 'spec' ? 'Behavioral spec' : 'REST contract'}</button>
                ))}
              </div>
              {tab === 'spec' && <SpecView spec={detail.spec} onRule={setHighlight} activeLine={highlight} />}
              {tab === 'contract' && (contractErr ? <ErrorBox>{contractErr}</ErrorBox> : contract ? <ContractView contract={contract} /> : <Loading />)}
            </div>
          </div>
        )}
      </Panel>
    </div>
  )
}
