export const NOT_AVAILABLE = 'not available for this run'

export interface FormattedMetric {
  text: string
  /** True when the backend reported null/undefined; shown as an em dash, never as 0. */
  missing: boolean
  title?: string
}

export function formatMetric(key: string, v: unknown): FormattedMetric {
  if (v === null || v === undefined) return { text: '—', missing: true, title: NOT_AVAILABLE }
  if (typeof v === 'boolean') return { text: v ? 'yes' : 'no', missing: false }
  if (typeof v === 'number') {
    if (/(_rate|coverage)$/.test(key) && v >= 0 && v <= 1) return { text: `${(v * 100).toFixed(1)}%`, missing: false }
    if (/usd/.test(key)) return { text: `$${v}`, missing: false }
    if (/seconds/.test(key)) return { text: `${v} s`, missing: false }
    return { text: Number.isInteger(v) ? v.toLocaleString('en-US') : String(v), missing: false }
  }
  if (typeof v === 'string') return { text: v, missing: false }
  return { text: JSON.stringify(v), missing: false }
}

export const prettyKey = (k: string): string => k.replace(/_/g, ' ')

export const pct = (v: number | null | undefined): string => (v === null || v === undefined ? '—' : `${(v * 100).toFixed(1)}%`)
