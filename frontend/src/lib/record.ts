import type { FieldDef } from '../types'

export interface RecordSegment {
  field: FieldDef
  text: string
  /** Index of the field in the layout (used for stable colouring). */
  index: number
}

/**
 * Splits a fixed-width record line into per-field segments using the offsets/lengths reported by
 * the backend. Characters beyond the last field (or a short line) are returned as `rest`/padded
 * segments exactly as received; nothing is invented.
 */
export function splitRecord(line: string, fields: FieldDef[]): { segments: RecordSegment[]; rest: string } {
  const sorted = [...fields].sort((a, b) => a.offset - b.offset)
  const segments = sorted.map((field, index) => ({ field, index, text: line.slice(field.offset, field.offset + field.length) }))
  const end = sorted.reduce((m, f) => Math.max(m, f.offset + f.length), 0)
  return { segments, rest: line.slice(end) }
}

export const FIELD_COLORS = ['#ffb000', '#33ff66', '#6ec1ff', '#ff8fa3', '#b48cff', '#f5e960', '#5ff0d0', '#ff9d5c']
export const fieldColor = (i: number): string => FIELD_COLORS[i % FIELD_COLORS.length]
