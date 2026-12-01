import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ContractView, SourceView } from '../components/Archaeology'
import { DiffView } from '../components/DiffView'
import { FieldLegend, RecordLine } from '../components/RecordLine'
import { Badge, Empty, ErrorBox, Loading, Panel, SeededBanner, short } from '../components/ui'
import { errMsg } from '../api'
import type { Contract, FieldDef, ProgramDetail } from '../types'
import { describe, papi, TERMINAL, type Counterexample, type ExecResult, type PublicConfig, type PublicEvent, type PublicRun, type VersionInfo } from './papi'

type View = 'home' | 'demo' | 'manual'

function useView(): [View, (v: View) => void] {
  const parse = () => (location.hash.replace('#/', '') as View) || 'home'
  const [v, setV] = useState<View>(['home', 'demo', 'manual'].includes(parse()) ? parse() : 'home')
  useEffect(() => {
    const f = () => setV(['home', 'demo', 'manual'].includes(parse()) ? parse() : 'home')
    window.addEventListener('hashchange', f)
    return () => window.removeEventListener('hashchange', f)
  }, [])
  return [v, (x) => { location.hash = `#/${x}` }]
}

export function PublicApp({ config }: { config: PublicConfig }) {
  const [view, go] = useView()
  const [pid, setPid] = useState(config.programs[0] ?? 'banking')
  return (
    <div className="scanlines min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-bg focus:text-amber focus:p-2">Skip to content</a>
      <header className="border-b border-line bg-panel/80 backdrop-blur sticky top-0 z-40">
        <div className="max-w-[1300px] mx-auto px-4 py-3 flex flex-wrap items-center gap-4 justify-between">
          <button className="text-left" onClick={() => go('home')} aria-label="NECRO home">
            <div className="text-amber text-2xl tracking-[0.35em] font-bold">NECRO</div>
            <div className="text-ink-dim text-xs">Bring dead code back to life. Prove it still behaves the same.</div>
          </button>
          <nav className="flex gap-1 text-sm" aria-label="Main">
            {(['home', 'demo', 'manual'] as View[]).map((v) => (
              <button key={v} onClick={() => go(v)} aria-current={view === v ? 'page' : undefined}
                className={`px-3 py-1.5 border-b-2 ${view === v ? 'border-amber text-amber' : 'border-transparent text-ink-dim hover:text-ink'}`}>
                {v === 'home' ? 'Overview' : v === 'demo' ? 'Guided demo' : 'Manual test'}
              </button>
            ))}
          </nav>
          <span role="status" data-testid="health-badge" className={`text-[11px] border px-2 py-1 rounded-sm ${config.sandbox === 'docker' ? 'border-phos-dim/70 text-phos-dim' : 'border-amber/70 text-amber'}`}
            title="Only allow-listed, maintainer-reviewed programs run on this server.">
            ● PUBLIC DEMO · sandbox: {config.sandbox === 'docker' ? 'DOCKER' : 'PROCESS LIMITS'} · live AI: {config.live_kiro_public ? 'on' : 'off'}
          </span>
        </div>
      </header>
      <main id="main" className="max-w-[1300px] mx-auto px-4 py-5 space-y-4">
        {view === 'home' && <Home config={config} pid={pid} setPid={setPid} onStart={() => go('demo')} onManual={() => go('manual')} />}
        {view === 'demo' && <Demo config={config} pid={pid} setPid={setPid} />}
        {view === 'manual' && <Manual pid={pid} setPid={setPid} />}
      </main>
      <footer className="max-w-[1300px] mx-auto px-4 py-6 text-[11px] text-ink-dim">
        Results are empirical: they cover the executed tests only and are not a proof of equivalence. Source, specs and Kiro artifacts:{' '}
        <a className="underline hover:text-amber" href="https://github.com/shreyasavant/NECRO_cobol2py" rel="noreferrer">github.com/shreyasavant/NECRO_cobol2py</a>
      </footer>
    </div>
  )
}

function ProgramPicker({ pid, setPid, programs }: { pid: string; setPid: (p: string) => void; programs: string[] }) {
  return (
    <label className="flex items-center gap-2 text-sm"><span className="label">Legacy program</span>
      <select className="input" value={pid} onChange={(e) => setPid(e.target.value)} aria-label="Legacy program">
        {programs.map((p) => <option key={p} value={p}>{p === 'banking' ? 'Legacy Banking Mainframe' : p === 'inventory' ? 'Legacy Inventory Management' : p}</option>)}
      </select></label>
  )
}

function Home({ config, pid, setPid, onStart, onManual }: { config: PublicConfig; pid: string; setPid: (p: string) => void; onStart: () => void; onManual: () => void }) {
  return (
    <>
      <Panel title="Verified software resurrection">
        <div className="space-y-3 max-w-3xl text-sm leading-relaxed">
          <p>NECRO runs a <span className="text-amber">real COBOL program</span> (compiled with GnuCOBOL on this server) beside its Python modernization,
            feeds both thousands of generated inputs, and flags any output that differs by a single byte. Differences are shrunk to minimal
            counterexamples, repaired, and re-tested on a held-out suite.</p>
          <p className="text-ink-dim">This public demo needs no login or API key. It runs only bundled, maintainer-reviewed programs. The candidate
            modernization contains defects that were <span className="text-amber">injected on purpose</span>, and the repairs are
            <span className="text-amber"> pre-reviewed patches</span>, not live AI. Live AI modernization with Kiro CLI runs only in the
            developer workflow (see the repository).</p>
          <div className="flex flex-wrap items-center gap-3 pt-2">
            <ProgramPicker pid={pid} setPid={setPid} programs={config.programs} />
            <button className="btn btn-amber" onClick={onStart} data-testid="start-demo">Start demo</button>
            <button className="btn" onClick={onManual}>Manual test mode</button>
          </div>
          <p className="text-[11px] text-ink-dim">Budget per suite: {config.max_test_cases.toLocaleString()} generated cases · job limit {config.job_timeout_s} s ·
            runs kept {Math.round(config.run_ttl_s / 60)} min in memory (lost on restart) · {config.max_concurrent_jobs} concurrent job(s).</p>
        </div>
      </Panel>
    </>
  )
}

function useProgram(pid: string) {
  const [prog, setProg] = useState<ProgramDetail | null>(null)
  const [versions, setVersions] = useState<VersionInfo[] | null>(null)
  const [contract, setContract] = useState<Contract | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => {
    let alive = true
    setProg(null); setVersions(null); setErr(null)
    Promise.all([papi.program(pid), papi.versions(pid), papi.contract(pid)])
      .then(([p, v, c]) => { if (alive) { setProg(p); setVersions(v); setContract(c) } })
      .catch((e) => alive && setErr(errMsg(e)))
    return () => { alive = false }
  }, [pid])
  return { prog, versions, contract, err }
}

function Step({ n, title, done, children, id }: { n: number; title: string; done?: boolean; children: React.ReactNode; id?: string }) {
  return (
    <Panel id={id} title={<span><span className="text-ink-dim">STEP {n} · </span>{title}</span>} right={done ? <Badge tone="green">done</Badge> : undefined}>
      {children}
    </Panel>
  )
}

function Demo({ config, pid, setPid }: { config: PublicConfig; pid: string; setPid: (p: string) => void }) {
  const { prog, versions, contract, err } = useProgram(pid)
  const [tab, setTab] = useState<'cobol' | 'python' | 'api'>('cobol')
  const [run, setRun] = useState<PublicRun | null>(null)
  const [events, setEvents] = useState<PublicEvent[]>([])
  const [runErr, setRunErr] = useState<string | null>(null)
  const [starting, setStarting] = useState(false)
  const esRef = useRef<EventSource | null>(null)

  const follow = useCallback((id: string) => {
    esRef.current?.close()
    const es = new EventSource(papi.eventsUrl(id))
    esRef.current = es
    const refresh = () => papi.run(id).then(setRun).catch((e) => setRunErr(errMsg(e)))
    const onEv = (m: MessageEvent) => {
      const e = JSON.parse(m.data) as PublicEvent
      setEvents((xs) => (xs.some((x) => x.seq === e.seq) ? xs : [...xs, e]))
      if (e.type === 'stage' || e.type === 'idle' || e.type === 'repair_applied' || e.type === 'timeout' || e.type === 'error') refresh()
    }
    for (const t of ['run_started', 'stage', 'suite_built', 'legacy_executed', 'differential_done', 'counterexample', 'validation_done', 'repair_applied', 'timeout', 'error', 'idle']) es.addEventListener(t, onEv as EventListener)
    es.addEventListener('end', () => { es.close(); refresh() })
    es.onerror = () => { if (es.readyState === EventSource.CLOSED) refresh() } // browser reconnects with Last-Event-ID; final state via GET
    refresh()
  }, [])
  useEffect(() => () => esRef.current?.close(), [])
  useEffect(() => { setRun(null); setEvents([]); setRunErr(null); esRef.current?.close() }, [pid])

  const start = async () => {
    setStarting(true); setRunErr(null); setEvents([])
    try {
      const { run_id } = await papi.startRun(pid, 1)
      follow(run_id)
    } catch (e) { setRunErr(errMsg(e)) } finally { setStarting(false) }
  }
  const repair = async () => {
    if (!run) return
    setRunErr(null)
    try { await papi.repair(run.id); follow(run.id) } catch (e) { setRunErr(errMsg(e)) }
  }

  if (err) return <ErrorBox>{err}</ErrorBox>
  if (!prog || !versions || !contract) return <Loading label="Loading program" />
  const fields = prog.spec.io_contract.input.fields as FieldDef[]
  const outFields = prog.spec.io_contract.output.fields as FieldDef[]
  const candidate = versions.find((v) => v.key === 'candidate')
  const first = run?.validations[0]
  const busy = !!run && (run.busy || !TERMINAL.has(run.status))
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3 justify-between">
        <ProgramPicker pid={pid} setPid={setPid} programs={config.programs} />
        <span className="text-[11px] text-ink-dim">COBOL sha256 {short(prog.source_sha256, 16)}</span>
      </div>
      {prog.seeded?.disclosure && <SeededBanner text={prog.seeded.disclosure} />}

      <Step n={1} title="Inspect the legacy source and its modernization" done>
        <div className="flex gap-1 mb-2" role="tablist">
          {([['cobol', 'Original COBOL'], ['python', 'Modern Python (candidate)'], ['api', 'Modern REST contract']] as const).map(([k, l]) => (
            <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`px-3 py-1 text-xs border ${tab === k ? 'border-amber text-amber' : 'border-line text-ink-dim'}`}>{l}</button>
          ))}
        </div>
        {tab === 'cobol' && <div className="max-h-[420px] overflow-auto"><SourceView source={prog.source} highlight={null} /></div>}
        {tab === 'python' && candidate && (
          <div>
            <p className="text-[11px] text-amber mb-1">{candidate.label} · {candidate.provenance} · sha256 {short(candidate.sha256, 16)}</p>
            <pre className="max-h-[420px] overflow-auto text-xs bg-black/40 p-3 border border-line">{candidate.source}</pre>
          </div>
        )}
        {tab === 'api' && <ContractView contract={contract} />}
      </Step>

      <Step n={2} title="Execute both on the same input">
        <DualExec pid={pid} fields={fields} outFields={outFields} apiKeys={prog.spec.io_contract.api_keys.input} versions={versions}
          initialVersion="candidate" presets={[{ label: 'Ordinary deposit', input: ordinaryInput(pid) }]} />
      </Step>

      <Step n={3} title="Run randomized differential tests" done={!!first}>
        <div className="flex flex-wrap items-center gap-3">
          <button className="btn btn-amber" onClick={start} disabled={starting || busy} data-testid="run-tests">
            {busy ? 'Running…' : run ? 'Run again' : 'Run verification'}
          </button>
          <span className="text-xs text-ink-dim">Example tests, then up to {config.max_test_cases.toLocaleString()} seeded cases (boundary, rounding-tie sweeps, relational edges, random). Seed 1.</span>
        </div>
        {runErr && <div className="mt-3"><ErrorBox>{runErr}</ErrorBox></div>}
        {run && <RunStatus run={run} />}
        {events.length > 0 && <EventTape events={events} />}
        {run?.examples && (
          <p className="mt-3 text-sm">Example-based tests: <span className={run.examples.passed === run.examples.n ? 'text-phos-dim' : 'text-ghost'}>{run.examples.passed}/{run.examples.n} pass</span>
            {run.examples.passed === run.examples.n && <span className="text-ink-dim"> (ordinary transactions look correct)</span>}</p>
        )}
        {first && <SuiteCard s={first} />}
        {first?.counterexamples.map((c, i) => <CounterexampleCard key={c.line} c={c} i={i} fields={fields} outFields={outFields} />)}
      </Step>

      <Step n={4} title="Apply a pre-reviewed repair and re-test" done={run?.status === 'validated'}>
        {!run || !first ? <Empty>Run the verification first.</Empty> : (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-3">
              <button className="btn btn-amber" onClick={repair} disabled={!run.next_repair || busy} data-testid="apply-repair">Apply pre-reviewed repair</button>
              <span className="text-xs text-ink-dim">{run.next_repair ? 'NECRO executes each reviewed fix on the counterexamples and applies the one that resolves them, then re-runs regression and held-out suites.' : run.status === 'validated' ? 'All discrepancies resolved on executed tests.' : 'No repair applicable now.'}</span>
            </div>
            {run.repairs.map((r, i) => (
              <div key={i} className="border border-line p-3 space-y-2" data-testid="repair-card">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-amber">Repair {i + 1}: {r.label}</span>
                  <Badge tone="violet" title={r.provenance}>PRE-REVIEWED · not live AI</Badge>
                  <span className="text-[11px] text-ink-dim">sha256 {short(r.sha256, 12)} · {r.file}</span>
                </div>
                <p className="text-xs"><span className="label">Why this fix: </span>
                  {r.selection.map((s) => `${s.defect} fix resolves ${s.resolves}/${s.of} counterexamples`).join(' · ')}</p>
                <p className="text-sm"><span className="label">Root cause ({r.root_cause_author}): </span>{r.root_cause}</p>
                <DiffView diff={r.diff} />
                <p className="text-xs">
                  Regression: <span className={r.result.regression_failed ? 'text-ghost' : 'text-phos-dim'}>{r.result.regression_cases - r.result.regression_failed}/{r.result.regression_cases} earlier counterexamples now pass</span>
                  {' · '}Development suite: <ResultText ok={r.result.development_passed} n={r.result.development_mismatches} />
                  {' · '}Held-out suite: <ResultText ok={r.result.heldout_passed} n={r.result.heldout_mismatches} />
                </p>
              </div>
            ))}
            {run.validations.slice(1).filter((s) => s.counterexamples.length > 0).slice(-2).map((s) => (
              <div key={s.kind + s.seed}>
                <p className="text-xs text-ghost">{s.kind} suite still finds discrepancies:</p>
                {s.counterexamples.slice(0, 2).map((c, i) => <CounterexampleCard key={c.line} c={c} i={i} fields={fields} outFields={outFields} />)}
              </div>
            ))}
          </div>
        )}
      </Step>

      <Step n={5} title="Download the evidence" done={run?.status === 'validated'}>
        {!run || busy || !first ? <Empty>Available when a run has finished.</Empty> : (
          <div className="space-y-2">
            <p className="text-lg text-amber" data-testid="final-label">{run.label}</p>
            <p className="text-xs text-ink-dim">Scope: {run.validations.reduce((a, s) => a + s.n_cases, 0).toLocaleString()} executed generated cases across {run.validations.length} suite(s)
              plus {run.examples?.n ?? 0} example tests; development seed {run.seed}, held-out seed {777001 + run.seed}. Not a proof of equivalence.</p>
            <a className="btn inline-block" href={papi.reportUrl(run.id)} download data-testid="download-report">Download JSON report</a>
          </div>
        )}
      </Step>
    </div>
  )
}

function ResultText({ ok, n }: { ok: boolean; n: number }) {
  return <span className={ok ? 'text-phos-dim' : 'text-ghost'}>{ok ? 'passed' : `${n} mismatches`}</span>
}

function RunStatus({ run }: { run: PublicRun }) {
  const tone = run.status === 'validated' || run.status === 'passed' ? 'green' : run.status === 'mismatch_found' || run.status === 'unresolved' ? 'amber' : run.status === 'timeout' || run.status === 'error' ? 'red' : 'dim'
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2" role="status" aria-live="polite">
      <Badge tone={tone}>{run.label}</Badge>
      {run.busy && <span className="text-xs text-ink-dim animate-pulse">working: {run.stage}</span>}
      {run.error && <span className="text-xs text-ghost">{run.error}</span>}
    </div>
  )
}

function EventTape({ events }: { events: PublicEvent[] }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => { ref.current?.scrollTo({ top: ref.current.scrollHeight }) }, [events.length])
  return (
    <div ref={ref} className="mt-3 max-h-40 overflow-auto bg-black/50 border border-line p-2 text-[11px] text-phos-dim" aria-label="Live verification events">
      {events.map((e) => <div key={e.seq}><span className="text-ink-dim">{String(e.seq).padStart(3, '0')}</span> {describe(e)}</div>)}
    </div>
  )
}

function SuiteCard({ s }: { s: PublicRun['validations'][number] }) {
  return (
    <div className="mt-3 grid grid-cols-2 md:grid-cols-5 gap-2 text-sm">
      {[['cases executed', s.n_cases.toLocaleString()], ['mismatches', s.n_mismatches], ['clusters', s.clusters.length],
        ['invariants held', `${s.invariants.filter((i) => i.applicable_modern && !i.violated_modern).length}/${s.invariants.length}`],
        ['wall time', `${s.wall_seconds} s`]].map(([k, v]) => (
        <div key={String(k)} className="border border-line bg-black/30 px-3 py-2"><div className="label">{k}</div><div className="text-lg text-phos-dim">{v}</div></div>
      ))}
      <div className="col-span-2 md:col-span-5 text-[11px] text-ink-dim">by origin: {Object.entries(s.by_origin).map(([k, v]) => `${k} ${v}`).join(' · ')} · sandbox {s.sandbox} · seed {s.seed} · candidate sha256 {short(s.impl_sha256, 12)}</div>
    </div>
  )
}

function CounterexampleCard({ c, i, fields, outFields }: { c: Counterexample; i: number; fields: FieldDef[]; outFields: FieldDef[] }) {
  const outNames = c.diff_fields.map((f) => outFields.find((o) => o.name.replace(/^OUT-/, '').toLowerCase().replace(/-/g, '_') === f)?.name).filter(Boolean) as string[]
  return (
    <div className="mt-3 border border-ghost/50 p-3 space-y-1" data-testid="counterexample">
      <div className="flex flex-wrap gap-2 items-center text-xs">
        <Badge tone="red">counterexample {i + 1}</Badge><span>{c.category} · fields {c.diff_fields.join(', ')} · {c.cluster_size} similar failing case(s)</span>
        <span className="text-ink-dim">minimized from {c.original_line} in {c.shrink_steps} steps ({c.shrink_candidates_run} candidates executed)</span>
      </div>
      <RecordLine line={c.line} fields={fields} label="IN-REC" />
      <RecordLine line={c.legacy_line} fields={outFields} label="COBOL OUT-REC" differing={outNames} />
      {c.modern_line ? <RecordLine line={c.modern_line} fields={outFields} label="PYTHON OUT-REC" differing={outNames} /> : <p className="text-ghost text-xs">Python: {c.error}</p>}
      <p className="text-xs"><span className="label">COBOL</span> {JSON.stringify(c.legacy)}<br /><span className="label">Python</span> {JSON.stringify(c.modern)}</p>
    </div>
  )
}

function ordinaryInput(pid: string): Record<string, string> {
  return pid === 'inventory'
    ? { op: 'ORD', onhand: '100', reserved: '10', qty: '5', reorder: '20', price: '10.00', dest: '0' }
    : { op: 'DEP', cat: 'S', bal: '1000.00', amt: '250.00', days: '0' }
}

function DualExec({ pid, fields, outFields, apiKeys, versions, initialVersion, presets }: {
  pid: string; fields: FieldDef[]; outFields: FieldDef[]; apiKeys: Record<string, string>; versions: VersionInfo[]; initialVersion: string
  presets: { label: string; input: Record<string, string> }[]
}) {
  const keys = useMemo(() => fields.map((f) => apiKeys[f.name]), [fields, apiKeys])
  const [inp, setInp] = useState<Record<string, string>>(() => presets[0]?.input ?? Object.fromEntries(keys.map((k) => [k, ''])))
  const [version, setVersion] = useState(initialVersion)
  const [res, setRes] = useState<ExecResult | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { setInp(presets[0]?.input ?? {}); setRes(null) }, [pid]) // eslint-disable-line react-hooks/exhaustive-deps
  const run = async () => {
    setBusy(true); setErr(null)
    try { setRes(await papi.execute(pid, version, inp)) } catch (e) { setErr(errMsg(e)); setRes(null) } finally { setBusy(false) }
  }
  const outNames = (res?.mismatch?.diff_fields ?? []).map((f) => outFields.find((o) => o.name.replace(/^OUT-/, '').toLowerCase().replace(/-/g, '_') === f)?.name).filter(Boolean) as string[]
  return (
    <div className="grid md:grid-cols-[340px_1fr] gap-4">
      <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); void run() }}>
        <label className="block"><span className="label">Modern version</span>
          <select className="input w-full mt-1" value={version} onChange={(e) => setVersion(e.target.value)} aria-label="Modern version">
            {versions.map((v) => <option key={v.key} value={v.key}>{v.label}</option>)}
          </select></label>
        {fields.map((f, i) => (
          <label key={f.name} className="block"><span className="label">{keys[i]} <span className="text-ink-dim">PIC {f.pic}</span></span>
            <input className="input w-full mt-1" value={inp[keys[i]] ?? ''} maxLength={Math.max(f.length, 16)} aria-label={keys[i]}
              onChange={(e) => setInp({ ...inp, [keys[i]]: e.target.value })} /></label>
        ))}
        <div className="flex flex-wrap gap-2">
          {presets.map((p) => <button type="button" key={p.label} className="btn text-xs" onClick={() => setInp(p.input)}>{p.label}</button>)}
          <button className="btn btn-amber" disabled={busy} data-testid="execute-both">{busy ? 'Executing…' : 'Execute both'}</button>
        </div>
      </form>
      <div className="space-y-2" aria-live="polite">
        {err && <ErrorBox>{err}</ErrorBox>}
        {!res && !err && <Empty>Execute a record to run the COBOL binary and the selected Python version on it.</Empty>}
        {res && (
          <>
            <div className="flex flex-wrap gap-2 items-center">
              {res.match ? <Badge tone="green">MATCH · byte-identical</Badge> : <Badge tone="red">MISMATCH · {res.mismatch?.diff_fields.join(', ')}</Badge>}
              <span className="text-[11px] text-ink-dim">{res.version_label} · sandbox {res.sandbox}</span>
            </div>
            <div className="bg-black p-3 border border-amber/40 text-amber text-xs">
              <div className="text-ink-dim">$ ./{pid} &lt; record.txt</div>
              <div>in  &gt; {res.input_line}</div><div>out &gt; {res.legacy.line}</div>
            </div>
            <RecordLine line={res.input_line} fields={fields} label="IN-REC" />
            <RecordLine line={res.legacy.line} fields={outFields} label="COBOL OUT-REC" differing={outNames} />
            {res.modern.line ? <RecordLine line={res.modern.line} fields={outFields} label="PYTHON OUT-REC" differing={outNames} /> : <p className="text-ghost text-xs">Python error: {res.modern.error}</p>}
            <FieldLegend fields={outFields} />
            <table className="text-xs w-full mt-2"><thead><tr className="text-ink-dim"><th className="text-left">field</th><th className="text-left">COBOL</th><th className="text-left">Python</th></tr></thead>
              <tbody>{Object.keys(res.legacy.fields).map((k) => (
                <tr key={k} className={res.legacy.fields[k] !== res.modern.fields[k] ? 'bg-ghost/10 text-ghost' : ''}><td>{k}</td><td>{res.legacy.fields[k]}</td><td>{res.modern.fields[k] ?? '—'}</td></tr>
              ))}</tbody></table>
          </>
        )}
      </div>
    </div>
  )
}

function Manual({ pid, setPid }: { pid: string; setPid: (p: string) => void }) {
  const { prog, versions, err } = useProgram(pid)
  const [cfgPrograms, setCfgPrograms] = useState<string[]>([pid])
  useEffect(() => { papi.config().then((c) => setCfgPrograms(c.programs)).catch(() => {}) }, [])
  if (err) return <ErrorBox>{err}</ErrorBox>
  if (!prog || !versions) return <Loading label="Loading program" />
  const fields = prog.spec.io_contract.input.fields as FieldDef[]
  const outFields = prog.spec.io_contract.output.fields as FieldDef[]
  return (
    <Panel title="Manual test mode" right={<ProgramPicker pid={pid} setPid={setPid} programs={cfgPrograms} />}>
      <p className="text-xs text-ink-dim mb-3">Type any record (invalid numbers are allowed; COBOL rejects them with R07). Choose which allow-listed modern version to compare against the COBOL binary.</p>
      <DualExec pid={pid} fields={fields} outFields={outFields} apiKeys={prog.spec.io_contract.api_keys.input} versions={versions} initialVersion="reference"
        presets={[{ label: 'Ordinary', input: ordinaryInput(pid) }]} />
    </Panel>
  )
}
