import { useEffect, useRef } from 'react'
import type { Contract, Spec } from '../types'
import { Badge } from './ui'

export function SourceView({ source, highlight }: { source: string; highlight: number | null }) {
  const lines = source.split('\n')
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (highlight === null || !ref.current) return
    const el = ref.current.querySelector<HTMLElement>(`[data-line="${highlight}"]`)
    if (el && ref.current) ref.current.scrollTop = Math.max(0, el.offsetTop - ref.current.clientHeight / 2)
  }, [highlight])
  return (
    <div ref={ref} tabIndex={0} role="region" aria-label="Legacy COBOL source" className="h-[420px] overflow-auto bg-black/50 border border-line rounded-sm text-[12px] leading-[1.45] relative" data-testid="source-view">
      {lines.map((l, i) => {
        const no = i + 1
        const on = highlight === no
        return (
          <div key={no} data-line={no} data-highlight={on || undefined} className={`flex ${on ? 'bg-amber/20 text-amber' : 'text-[#c8b27a]'}`}>
            <span className="select-none w-10 text-right pr-2 text-ink-dim/70 shrink-0">{no}</span>
            <span className="whitespace-pre pr-3">{l || ' '}</span>
          </div>
        )
      })}
    </div>
  )
}

export function SpecView({ spec, onRule, activeLine }: { spec: Spec; onRule: (line: number) => void; activeLine: number | null }) {
  const io = spec.io_contract
  return (
    <div className="space-y-4">
      <div>
        <h3 className="label mb-1">Fields (offset / length from the COBOL layout)</h3>
        <div className="overflow-x-auto">
          <table className="tbl" data-testid="fields-table">
            <thead><tr><th>Record</th><th>Field</th><th>PIC</th><th>Offset</th><th>Length</th><th>Kind</th><th>Line</th></tr></thead>
            <tbody>
              {([['IN', io.input], ['OUT', io.output]] as const).flatMap(([k, g]) => g.fields.map((f) => (
                <tr key={k + f.name}>
                  <td className="text-ink-dim">{g.group}</td><td className="text-amber">{f.name}</td><td>{f.pic}</td>
                  <td>{f.offset}</td><td>{f.length}</td><td>{f.kind}{f.signed ? ' signed' : ''}{f.scale ? ` scale ${f.scale}` : ''}</td>
                  <td>
                    <button className="underline decoration-dotted hover:text-amber" onClick={() => onRule(f.line)} aria-label={`Show ${f.name} declaration at line ${f.line}`}>{f.line}</button>
                  </td>
                </tr>
              )))}
            </tbody>
          </table>
        </div>
      </div>
      <div>
        <h3 className="label mb-1">Rules ({spec.rules.length}) — click to highlight the source line</h3>
        <div className="max-h-72 overflow-auto border border-line rounded-sm">
          <table className="tbl">
            <thead><tr><th>ID</th><th>Paragraph</th><th>Line</th><th>Statement</th></tr></thead>
            <tbody>
              {spec.rules.map((r) => (
                <tr key={r.id} className={activeLine === r.line ? 'bg-amber/10' : ''}>
                  <td>{r.id}</td><td className="text-ink-dim">{r.paragraph}</td>
                  <td>
                    <button className="underline decoration-dotted text-amber hover:bg-amber/10 px-1" onClick={() => onRule(r.line)} aria-label={`Highlight rule ${r.id} at source line ${r.line}`}>L{r.line}</button>
                  </td>
                  <td className="whitespace-pre-wrap break-all">{r.text}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <div className="grid md:grid-cols-2 gap-4">
        <div>
          <h3 className="label mb-1">Invariants ({spec.invariants.length})</h3>
          <ul className="space-y-1">{spec.invariants.map((i) => <li key={i.id}><Badge>{i.id}</Badge> {i.description}</li>)}</ul>
          {spec.metamorphic_relations.length > 0 && (
            <>
              <h3 className="label mt-3 mb-1">Metamorphic relations ({spec.metamorphic_relations.length})</h3>
              <ul className="space-y-1">{spec.metamorphic_relations.map((i) => <li key={i.id}><Badge>{i.id}</Badge> {i.description}</li>)}</ul>
            </>
          )}
        </div>
        <div>
          <h3 className="label mb-1">Boundary literals ({spec.boundary_literals.length})</h3>
          <p className="flex flex-wrap gap-1">{spec.boundary_literals.map((b, i) => <Badge key={i} tone="amber">{b}</Badge>)}</p>
          <h3 className="label mt-3 mb-1">Reject codes</h3>
          <p className="flex flex-wrap gap-1">{spec.reject_codes.map((b) => <Badge key={b} tone="red">{b}</Badge>)}</p>
          <h3 className="label mt-3 mb-1">Paragraphs</h3>
          <ul>{spec.paragraphs.map((p) => (
            <li key={p.name}><button className="hover:text-amber underline decoration-dotted" onClick={() => onRule(p.line)}>{p.name}</button> <span className="text-ink-dim">L{p.line}–{p.end_line}</span></li>
          ))}</ul>
        </div>
      </div>
    </div>
  )
}

export function ContractView({ contract }: { contract: Contract }) {
  const req = contract.request
  const res = contract.response
  const table = (title: string, s: Contract['request']) => (
    <div>
      <h3 className="label mb-1">{title}</h3>
      <table className="tbl">
        <thead><tr><th>Key</th><th>Type</th><th>Description</th><th>Required</th></tr></thead>
        <tbody>{Object.entries(s.properties).map(([k, v]) => (
          <tr key={k}><td className="text-amber">{k}</td><td>{v.type}</td><td>{v.description}</td><td>{s.required?.includes(k) ? 'yes' : 'no'}</td></tr>
        ))}</tbody>
      </table>
    </div>
  )
  return (
    <div className="space-y-3">
      <p><Badge tone="green">{contract.endpoint}</Badge></p>
      <div className="grid lg:grid-cols-2 gap-4">{table('Request', req)}{table('Response', res)}</div>
      <ul className="text-ink-dim list-disc pl-5">{contract.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
    </div>
  )
}
