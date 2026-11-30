import { useEffect, useRef, useState } from 'react'
import type { NecroEvent } from '../types'

const TONE: Record<string, string> = {
  stage: 'text-phos-dim', error: 'text-[#ff9a86]', reference_modified: 'text-[#ff9a86]', counterexample: 'text-amber',
  run_finished: 'text-amber font-bold', llm_call: 'text-[#c9adff]',
}

export function summarize(e: NecroEvent): string {
  const p = e.payload
  if (e.type === 'stage') {
    const extra = ['iteration', 'n_cases', 'n_mismatches', 'passed', 'label'].filter((k) => p[k] !== undefined).map((k) => `${k}=${String(p[k])}`).join(' ')
    return `${String(p.stage)} ${String(p.status)}${extra ? ' ' + extra : ''}`
  }
  const json = JSON.stringify(p)
  return json.length > 220 ? json.slice(0, 220) + '…' : json
}

export function EventLog({ events, status }: { events: NecroEvent[]; status: string }) {
  const ref = useRef<HTMLDivElement>(null)
  const [follow, setFollow] = useState(true)
  useEffect(() => {
    if (follow && ref.current) ref.current.scrollTop = ref.current.scrollHeight
  }, [events.length, follow])
  return (
    <div>
      <div className="flex items-center justify-between mb-1 text-[11px] text-ink-dim">
        <span>{events.length} events · stream {status}</span>
        <label className="flex items-center gap-1 cursor-pointer"><input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} /> follow tail</label>
      </div>
      <div
        ref={ref} tabIndex={0} role="log" aria-live="off" aria-label="Run event log"
        className="h-64 overflow-y-auto bg-black/60 border border-line rounded-sm p-2 text-[11.5px] leading-[1.35]"
        data-testid="event-log"
      >
        {events.length === 0 && <div className="text-ink-dim">No events yet. Start a run or load a past run.</div>}
        {events.map((e) => (
          <div key={e.seq} className={`flex gap-2 ${TONE[e.type] ?? 'text-ink'}`}>
            <span className="text-ink-dim shrink-0">{String(e.seq).padStart(3, '0')}</span>
            <span className="text-ink-dim shrink-0">{new Date(e.ts * 1000).toISOString().slice(11, 23)}</span>
            <span className="shrink-0 w-[8.5rem] truncate text-amber-dim">{e.agent}</span>
            <span className="shrink-0 w-[8.5rem] truncate">{e.type}</span>
            <span className="break-all">{summarize(e)}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
