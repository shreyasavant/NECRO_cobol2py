import type { LoopIteration } from '../lib/pipeline'

/** TESTING/REPAIR loop: one bar per iteration, height = mismatches reported by the TESTING completed event. */
export function LoopIndicator({ loop }: { loop: LoopIteration[] }) {
  if (!loop.length) return <p className="text-ink-dim">No TESTING iteration has completed yet.</p>
  const max = Math.max(1, ...loop.map((l) => l.n_mismatches))
  return (
    <ol className="flex flex-wrap gap-3 items-end" aria-label="Testing and repair iterations" data-testid="loop-indicator">
      {loop.map((l, i) => (
        <li key={l.iteration} className="flex flex-col items-center gap-1 min-w-[84px]">
          <span className={`text-lg ${l.n_mismatches ? 'text-amber' : 'text-phos-dim'}`}>{l.n_mismatches}</span>
          <div className="w-10 h-14 flex items-end bg-black/40 border border-line">
            <div className={l.n_mismatches ? 'bg-amber/70 w-full' : 'bg-phos/50 w-full'} style={{ height: `${Math.max(l.n_mismatches ? 6 : 3, (l.n_mismatches / max) * 100)}%` }} />
          </div>
          <span className="text-[11px] text-ink-dim">iter {l.iteration}</span>
          <span className="text-[10px] text-ink-dim">{l.n_cases.toLocaleString('en-US')} cases</span>
          <span className={`text-[10px] uppercase ${l.passed ? 'text-phos-dim' : 'text-[#ff9a86]'}`}>{l.passed ? 'passed' : 'failed'}</span>
          {i < loop.length - 1 && <span className="sr-only">then repair</span>}
        </li>
      ))}
    </ol>
  )
}
