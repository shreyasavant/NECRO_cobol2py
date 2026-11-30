export type Row = (string | number | null)[]

export interface Band {
  origin: string
  y0: number
  cols: number
  nRows: number
  /** Indices into the original rows array, in draw order. */
  indices: number[]
}

export const CELL = 5
export const GAP = 1
export const BAND_GAP = 22
export const PAD = 4

/** Lays visible rows out as one wrapped grid per origin. Pure and deterministic. */
export function layoutBands(rows: Row[], visible: (r: Row) => boolean, width: number): { bands: Band[]; height: number } {
  const step = CELL + GAP
  const cols = Math.max(1, Math.floor((width - PAD * 2) / step))
  const byOrigin = new Map<string, number[]>()
  rows.forEach((r, i) => {
    if (!visible(r)) return
    const o = String(r[0])
    const a = byOrigin.get(o)
    if (a) a.push(i)
    else byOrigin.set(o, [i])
  })
  const bands: Band[] = []
  let y = PAD
  for (const [origin, indices] of byOrigin) {
    const nRows = Math.ceil(indices.length / cols)
    bands.push({ origin, y0: y + BAND_GAP, cols, nRows, indices })
    y += BAND_GAP + nRows * step + 8
  }
  return { bands, height: Math.max(y + PAD, 40) }
}

/** Maps a canvas coordinate to a row index, or null. */
export function hitTest(bands: Band[], x: number, y: number): number | null {
  const step = CELL + GAP
  for (const b of bands) {
    if (y >= b.y0 && y < b.y0 + b.nRows * step) {
      const col = Math.floor((x - PAD) / step)
      const row = Math.floor((y - b.y0) / step)
      if (col < 0 || col >= b.cols) return null
      const idx = row * b.cols + col
      return idx < b.indices.length ? b.indices[idx] : null
    }
  }
  return null
}
