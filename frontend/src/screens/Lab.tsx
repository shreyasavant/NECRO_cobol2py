import { useEffect, useMemo, useState } from 'react'
import { api, errMsg } from '../api'
import { useStore } from '../store'
import { FieldLegend, RecordLine } from '../components/RecordLine'
import { Badge, Empty, ErrorBox, Loading, Panel, SeededBanner } from '../components/ui'
import type { Counterexample, ExecResult, ProgramDetail } from '../types'

interface ImplOption { value: string; label: string }

function useImplOptions(detail: ProgramDetail | null): ImplOption[] {
  const { runs } = useStore()
  const [extra, setExtra] = useState<ImplOption[]>([])
  const finished = useMemo(() => (runs ?? []).filter((r) => r.program_id === detail?.id && r.finished_at).slice(0, 6), [runs, detail?.id])
  useEffect(() => {
    let alive = true
    Promise.all(finished.map((r) => api.run(r.id).catch(() => null))).then((ds) => {
      if (!alive) return
      const opts: ImplOption[] = []
      for (const d of ds) {
        if (!d) continue
        const ns = d.artifacts.map((a) => /^impl_(\d+)$/.exec(a)?.[1]).filter((x): x is string => !!x).map(Number).sort((a, b) => a - b)
        for (const n of ns) opts.push({ value: `run:${d.id}:${n}`, label: `run ${d.id.slice(-13)} · iteration ${n}${n === 0 ? ' (initial)' : ''} [${d.status}]` })
      }
      setExtra(opts)
    })
    return () => { alive = false }
  }, [finished])
  if (!detail) return []
  const base: ImplOption[] = []
  if (detail.has_reference_modern) base.push({ value: 'reference', label: 'reference (curated correct modern)' })
  if (detail.has_seeded_scenario) base.push({ value: 'seeded', label: 'seeded (SEEDED DEMONSTRATION: injected defects)' })
  return [...base, ...extra]
}

export function Lab() {
  const { detail, detailLoading, detailError, runs } = useStore()
  const spec = detail?.spec
  const inFields = spec?.io_contract.input.fields ?? []
  const outFields = spec?.io_contract.output.fields ?? []
  const inKeys = spec?.io_contract.api_keys.input ?? {}
  const outKeys = spec?.io_contract.api_keys.output ?? {}
  const impls = useImplOptions(detail)
  const [impl, setImpl] = useState('')
  const [values, setValues] = useState<Record<string, string>>({})
  const [res, setRes] = useState<ExecResult | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [presets, setPresets] = useState<{ label: string; ce: Counterexample }[]>([])
  const [presetErr, setPresetErr] = useState<string | null>(null)

  useEffect(() => {
    if (!spec) return
    const init: Record<string, string> = {}
    for (const f of spec.io_contract.input.fields) init[spec.io_contract.api_keys.input[f.name]] = f.kind === 'numeric' ? (f.scale ? `0.${'0'.repeat(f.scale)}` : '0') : ''
    setValues(init); setRes(null); setErr(null)
  }, [spec])
  useEffect(() => { if (!impl && impls.length) setImpl(impls[0].value) }, [impls, impl])

  // Counterexample presets come from the latest finished run's report for this program.
  const latest = useMemo(() => (runs ?? []).find((r) => r.program_id === detail?.id && r.finished_at), [runs, detail?.id])
  useEffect(() => {
    setPresets([]); setPresetErr(null)
    if (!latest) return
    let alive = true
    api.report(latest.id).then((r) => {
      if (!alive) return
      setPresets(r.defects_detected.flatMap((d) => d.minimized_counterexample ? [{ label: `${d.category}: ${d.diff_fields.join(', ')}`, ce: d.minimized_counterexample }] : []))
    }).catch((e) => alive && setPresetErr(errMsg(e)))
    return () => { alive = false }
  }, [latest])

  const run = async () => {
    if (!detail) return
    setBusy(true); setErr(null)
    try { setRes(await api.execute(detail.id, values, impl)) } catch (e) { setErr(errMsg(e)); setRes(null) } finally { setBusy(false) }
  }

  if (detailLoading) return <Loading label="Loading program" />
  if (detailError) return <ErrorBox>{detailError}</ErrorBox>
  if (!detail || !spec) return <Empty>Select a program in the Resurrection Chamber first.</Empty>

  const diffKeys = res?.mismatch?.diff_fields ?? []
  const diffCobol = outFields.filter((f) => diffKeys.includes(outKeys[f.name])).map((f) => f.name)
  const keyOrder = outFields.map((f) => outKeys[f.name])

  return (
    <div className="space-y-4">
      {impl === 'seeded' && detail.seeded && <SeededBanner label={detail.seeded.label} text={detail.seeded.disclosure} />}
      <div className="grid lg:grid-cols-[1fr_2fr] gap-4">
        <Panel title={`Shared input · ${detail.id}`} id="lab-input">
          <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); void run() }}>
            <label className="block"><span className="label">Modern implementation</span>
              <select className="input mt-1" value={impl} onChange={(e) => setImpl(e.target.value)} aria-label="Implementation">
                {impls.length === 0 && <option value="">none available</option>}
                {impls.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select></label>
            {inFields.map((f) => {
              const k = inKeys[f.name]
              return (
                <label key={f.name} className="block"><span className="label">{k} <span className="normal-case text-ink-dim/80">{f.name} PIC {f.pic} ({f.kind}{f.signed ? ', signed' : ''})</span></span>
                  <input className="input mt-1" value={values[k] ?? ''} onChange={(e) => setValues((v) => ({ ...v, [k]: e.target.value }))} aria-label={`${k} (${f.pic})`} maxLength={f.kind === 'alnum' ? f.length : 40} spellCheck={false} /></label>
              )
            })}
            <button className="btn" type="submit" disabled={busy || !impl}>{busy ? 'Executing…' : 'Execute both'}</button>
          </form>
          <div className="mt-4">
            <h3 className="label mb-1">Minimized counterexamples {latest && <span className="normal-case text-ink-dim/80">(run {latest.id.slice(-13)})</span>}</h3>
            {!latest && <p className="text-ink-dim">No finished run for this program yet.</p>}
            {presetErr && <ErrorBox>{presetErr}</ErrorBox>}
            {latest && !presetErr && presets.length === 0 && <p className="text-ink-dim">That run recorded no counterexamples.</p>}
            <div className="flex flex-col gap-1">
              {presets.map((p, i) => (
                <button key={i} className="btn btn-quiet text-left normal-case" onClick={() => setValues({ ...values, ...p.ce.input })} aria-label={`Load counterexample ${p.label}`}>{p.label}</button>
              ))}
            </div>
          </div>
        </Panel>

        <div className="space-y-4">
          {err && <ErrorBox title="Execution failed">{err}</ErrorBox>}
          {!res && !err && <Panel><Empty>Execute a record to compare the COBOL binary with the modern implementation.</Empty></Panel>}
          {res && (
            <>
              <div role="status" data-testid="match-status">
                {res.match ? <Badge tone="green">outputs match byte for byte</Badge> : <Badge tone="red">mismatch: {diffKeys.join(', ') || 'see lines'}</Badge>}
                {' '}<span className="text-ink-dim text-[11px]">implementation {res.implementation} · sandbox {res.sandbox}</span>
              </div>
              <div className="grid md:grid-cols-2 gap-4">
                <section aria-label="Original COBOL terminal" className="bg-black border border-amber/50 rounded-sm shadow-amber p-3 text-amber">
                  <div className="text-[11px] uppercase tracking-widest text-amber-dim mb-2">Original COBOL terminal</div>
                  <div className="whitespace-pre overflow-x-auto" data-testid="cobol-terminal">
                    <div className="text-amber-dim">$ ./{detail.id} &lt; record.txt</div>
                    <div className="mt-1 text-[#a8832b]">in  &gt; <span className="text-amber">{res.input_line}</span></div>
                    <div>out &gt; <span className="text-amber font-bold">{res.legacy.line}</span></div>
                  </div>
                </section>
                <Panel title={`Modern application (${res.implementation})`} id="modern-panel">
                  <table className="tbl" data-testid="fields-compare">
                    <thead><tr><th>Field</th><th>COBOL</th><th>Modern</th></tr></thead>
                    <tbody>
                      {keyOrder.map((k) => {
                        const d = diffKeys.includes(k)
                        return (
                          <tr key={k} data-differs={d || undefined} className={d ? 'bg-ghost/15' : ''}>
                            <td className="text-ink-dim">{k}</td>
                            <td className="text-amber">{res.legacy.fields[k] ?? '—'}</td>
                            <td className={d ? 'text-[#ff9a86] font-bold' : 'text-phos-dim'}>{res.modern.fields[k] ?? '—'}{d && <span className="sr-only"> (differs)</span>}</td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                  {res.modern.error && <div className="mt-2"><ErrorBox title="Modern error">{res.modern.error}</ErrorBox></div>}
                </Panel>
              </div>
              <Panel title="Byte-level records" id="bytes">
                <div className="space-y-3">
                  <RecordLine line={res.input_line} fields={inFields} label="IN-REC (input)" />
                  <RecordLine line={res.legacy.line} fields={outFields} label="OUT-REC from COBOL" differing={diffCobol} />
                  <RecordLine line={res.modern.line} fields={outFields} label="OUT-REC encoded from modern output" differing={diffCobol} />
                  <FieldLegend fields={outFields} />
                </div>
              </Panel>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
