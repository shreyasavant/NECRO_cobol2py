import { useEffect, useMemo, useRef, useState } from 'react'
import { BAND_GAP, CELL, GAP, PAD, hitTest, layoutBands, type Band, type Row } from '../lib/ghost'

export const STATUS_COLOR: Record<number, string> = { 0: '#1f6b3a', 1: '#ff7a3c', 2: '#b48cff' }
export const STATUS_LABEL: Record<number, string> = { 0: 'pass', 1: 'mismatch', 2: 'invariant violation' }

interface Props {
  rows: Row[]
  columns: string[]
  visible: (r: Row) => boolean
  onSelect: (index: number | null) => void
  selected: number | null
}

export function GhostCanvas({ rows, columns, visible, onSelect, selected }: Props) {
  const wrap = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const [width, setWidth] = useState(900)
  const [hover, setHover] = useState<{ i: number; x: number; y: number } | null>(null)

  useEffect(() => {
    if (!wrap.current) return
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(280, Math.floor(e.contentRect.width))))
    ro.observe(wrap.current)
    return () => ro.disconnect()
  }, [])

  const { bands, height } = useMemo(() => layoutBands(rows, visible, width), [rows, visible, width])
  const bandsRef = useRef<Band[]>(bands)
  bandsRef.current = bands

  useEffect(() => {
    const c = canvas.current
    if (!c) return
    const dpr = window.devicePixelRatio || 1
    c.width = width * dpr
    c.height = height * dpr
    c.style.width = `${width}px`
    c.style.height = `${height}px`
    const g = c.getContext('2d')
    if (!g) return
    g.setTransform(dpr, 0, 0, dpr, 0, 0)
    g.clearRect(0, 0, width, height)
    const step = CELL + GAP
    g.font = '11px ui-monospace, Menlo, monospace'
    for (const b of bands) {
      g.fillStyle = '#d9a033'
      g.fillText(`${b.origin} · ${b.indices.length.toLocaleString('en-US')}`, PAD, b.y0 - BAND_GAP + 14)
      // Passing cells first, then flagged cells on top so ghosts are never hidden.
      for (const pass of [true, false]) {
        g.save()
        if (!pass) { g.shadowColor = 'rgba(255,90,60,.9)'; g.shadowBlur = 8 }
        for (let k = 0; k < b.indices.length; k++) {
          const s = Number(rows[b.indices[k]][1])
          if ((s === 0) !== pass) continue
          g.fillStyle = STATUS_COLOR[s] ?? '#888'
          g.fillRect(PAD + (k % b.cols) * step, b.y0 + Math.floor(k / b.cols) * step, CELL, CELL)
        }
        g.restore()
      }
    }
    if (selected !== null) {
      for (const b of bands) {
        const k = b.indices.indexOf(selected)
        if (k >= 0) {
          g.strokeStyle = '#ffffff'
          g.lineWidth = 1.5
          g.strokeRect(PAD + (k % b.cols) * step - 1.5, b.y0 + Math.floor(k / b.cols) * step - 1.5, CELL + 3, CELL + 3)
        }
      }
    }
  }, [bands, rows, width, height, selected])

  const pos = (e: React.MouseEvent) => {
    const r = canvas.current!.getBoundingClientRect()
    return { x: e.clientX - r.left, y: e.clientY - r.top }
  }
  const row = hover ? rows[hover.i] : null

  return (
    <div ref={wrap} className="relative w-full">
      <canvas
        ref={canvas}
        data-testid="ghost-canvas"
        role="img"
        aria-label={`Field of ${bands.reduce((n, b) => n + b.indices.length, 0)} test cases coloured by status. Use the mismatch list below for keyboard access.`}
        className="block cursor-crosshair bg-black/40 border border-line rounded-sm"
        onMouseMove={(e) => { const p = pos(e); const i = hitTest(bandsRef.current, p.x, p.y); setHover(i === null ? null : { i, x: p.x, y: p.y }) }}
        onMouseLeave={() => setHover(null)}
        onClick={(e) => { const p = pos(e); onSelect(hitTest(bandsRef.current, p.x, p.y)) }}
      />
      {hover && row && (
        <div role="tooltip" className="absolute z-10 pointer-events-none bg-bg border border-amber/60 px-2 py-1 text-[11px] shadow-amber" style={{ left: Math.min(hover.x + 12, width - 240), top: hover.y + 14 }}>
          <div style={{ color: STATUS_COLOR[Number(row[1])] === '#1f6b3a' ? '#5fd583' : STATUS_COLOR[Number(row[1])] }}>{STATUS_LABEL[Number(row[1])] ?? `status ${row[1]}`} · {String(row[0])}{row[2] !== null && row[2] !== undefined ? ` · cluster ${row[2]}` : ''}</div>
          {columns.slice(3).map((c, i) => <div key={c}><span className="text-ink-dim">{c}</span> {String(row[i + 3]) || '""'}</div>)}
        </div>
      )}
    </div>
  )
}
