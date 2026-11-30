/** Hand-rolled SVG horizontal bar chart. Values are plotted exactly as provided. */
export interface BarDatum { label: string; value: number | null; color?: string; note?: string }

export function HBars({ data, max, format = (v) => String(v), ariaLabel }: { data: BarDatum[]; max?: number; format?: (v: number) => string; ariaLabel: string }) {
  const m = max ?? Math.max(1, ...data.map((d) => d.value ?? 0))
  const rowH = 24
  const labelW = 150
  return (
    <svg role="img" aria-label={ariaLabel} width="100%" viewBox={`0 0 600 ${data.length * rowH + 4}`} className="font-mono text-[11px]">
      {data.map((d, i) => {
        const w = d.value === null ? 0 : (d.value / m) * (600 - labelW - 80)
        return (
          <g key={d.label} transform={`translate(0 ${i * rowH + 2})`}>
            <text x={0} y={14} fill="#9aa69f">{d.label.length > 22 ? d.label.slice(0, 21) + '…' : d.label}</text>
            <rect x={labelW} y={3} width={Math.max(d.value ? w : 0, d.value ? 1 : 0)} height={14} fill={d.color ?? '#ffb000'} opacity={0.85} />
            <text x={labelW + Math.max(w, 0) + 6} y={14} fill={d.value === null ? '#9aa69f' : '#d6ddd8'}>
              {d.value === null ? '—' : format(d.value)}
              {d.value === null && <title>not available for this run</title>}
            </text>
          </g>
        )
      })}
    </svg>
  )
}

/** Mismatches per iteration as an SVG column chart. */
export function IterationChart({ points }: { points: { iteration: number; n_mismatches: number; passed: boolean }[] }) {
  if (!points.length) return <p className="text-ink-dim">No iterations recorded.</p>
  const W = Math.max(320, points.length * 90)
  const H = 170
  const max = Math.max(1, ...points.map((p) => p.n_mismatches))
  const bw = 40
  return (
    <svg role="img" aria-label={`Mismatches per iteration: ${points.map((p) => `iteration ${p.iteration}: ${p.n_mismatches}`).join(', ')}`} viewBox={`0 0 ${W} ${H}`} width="100%" style={{ maxWidth: W }} className="font-mono text-[11px]">
      <line x1={10} x2={W - 10} y1={H - 30} y2={H - 30} stroke="#2a322d" />
      {points.map((p, i) => {
        const x = 30 + i * ((W - 60) / Math.max(1, points.length))
        const h = (p.n_mismatches / max) * (H - 70)
        return (
          <g key={p.iteration}>
            <rect x={x} y={H - 30 - h} width={bw} height={Math.max(h, p.n_mismatches ? 2 : 1)} fill={p.passed ? '#33ff66' : '#ffb000'} opacity={0.8} />
            <text x={x + bw / 2} y={H - 34 - h} textAnchor="middle" fill="#d6ddd8">{p.n_mismatches}</text>
            <text x={x + bw / 2} y={H - 12} textAnchor="middle" fill="#9aa69f">iter {p.iteration}</text>
          </g>
        )
      })}
    </svg>
  )
}
