import { parseUnifiedDiff } from '../lib/diff'

const cls = { add: 'bg-phos/10 text-[#8bf0a8]', del: 'bg-ghost/10 text-[#ff9a86]', hunk: 'text-[#6ec1ff]', meta: 'text-ink-dim', ctx: 'text-ink' } as const
const mark = { add: '+', del: '-', hunk: '', meta: '', ctx: ' ' } as const

export function DiffView({ diff }: { diff: string }) {
  const lines = parseUnifiedDiff(diff)
  if (!lines.length) return <p className="text-ink-dim">Empty diff.</p>
  return (
    <pre className="overflow-x-auto bg-black/50 border border-line rounded-sm text-[12px] leading-5" aria-label="Unified diff">
      {lines.map((l, i) => (
        <div key={i} data-kind={l.kind} className={`flex ${cls[l.kind]}`}>
          <span className="select-none w-9 text-right pr-1 text-ink-dim/70 shrink-0">{l.oldNo ?? ''}</span>
          <span className="select-none w-9 text-right pr-2 text-ink-dim/70 shrink-0">{l.newNo ?? ''}</span>
          <span className="select-none w-4 shrink-0">{mark[l.kind]}</span>
          <span className="whitespace-pre pr-3">{l.kind === 'hunk' || l.kind === 'meta' ? l.text : l.text || ' '}</span>
        </div>
      ))}
    </pre>
  )
}
