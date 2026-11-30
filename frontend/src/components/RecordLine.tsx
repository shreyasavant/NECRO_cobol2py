import type { FieldDef } from '../types'
import { fieldColor, splitRecord } from '../lib/record'

/** Renders a fixed-width record with each field's byte range coloured; differing fields get an underline. */
export function RecordLine({ line, fields, label, differing = [] }: { line: string; fields: FieldDef[]; label: string; differing?: string[] }) {
  const { segments, rest } = splitRecord(line, fields)
  return (
    <div>
      <div className="label mb-0.5">{label} <span className="text-ink-dim/70">({line.length} bytes)</span></div>
      <div className="font-mono whitespace-pre overflow-x-auto" role="img" aria-label={`${label}: ${line}`}>
        {segments.map((s) => {
          const diff = differing.includes(s.field.name)
          return (
            <span
              key={s.field.name}
              title={`${s.field.name} ${s.field.pic} offset ${s.field.offset} length ${s.field.length}`}
              data-field={s.field.name}
              style={{ color: fieldColor(s.index), borderBottom: `2px solid ${diff ? '#ff5a3c' : fieldColor(s.index) + '55'}`, background: diff ? 'rgba(255,90,60,.15)' : undefined }}
              className="px-[1px] mr-[2px]"
            >
              {s.text || '∅'}
            </span>
          )
        })}
        {rest && <span className="text-ink-dim">{rest}</span>}
      </div>
    </div>
  )
}

export function FieldLegend({ fields }: { fields: FieldDef[] }) {
  return (
    <ul className="flex flex-wrap gap-x-3 gap-y-1 text-[11px]" aria-label="Field legend">
      {[...fields].sort((a, b) => a.offset - b.offset).map((f, i) => (
        <li key={f.name}><span style={{ color: fieldColor(i) }}>■</span> {f.name} <span className="text-ink-dim">[{f.offset}..{f.offset + f.length - 1}]</span></li>
      ))}
    </ul>
  )
}
