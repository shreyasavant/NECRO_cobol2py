export type DiffLineKind = 'add' | 'del' | 'hunk' | 'meta' | 'ctx'
export interface DiffLine {
  kind: DiffLineKind
  text: string
  oldNo: number | null
  newNo: number | null
}

/** Parses a unified diff into classified lines with old/new line numbers. */
export function parseUnifiedDiff(diff: string): DiffLine[] {
  const out: DiffLine[] = []
  let o = 0
  let n = 0
  const lines = diff.split('\n')
  if (lines.length && lines[lines.length - 1] === '') lines.pop()
  for (const raw of lines) {
    if (raw.startsWith('---') || raw.startsWith('+++')) {
      out.push({ kind: 'meta', text: raw, oldNo: null, newNo: null })
    } else if (raw.startsWith('@@')) {
      const m = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(raw)
      if (m) {
        o = parseInt(m[1], 10)
        n = parseInt(m[2], 10)
      }
      out.push({ kind: 'hunk', text: raw, oldNo: null, newNo: null })
    } else if (raw.startsWith('+')) {
      out.push({ kind: 'add', text: raw.slice(1), oldNo: null, newNo: n++ })
    } else if (raw.startsWith('-')) {
      out.push({ kind: 'del', text: raw.slice(1), oldNo: o++, newNo: null })
    } else {
      out.push({ kind: 'ctx', text: raw.startsWith(' ') ? raw.slice(1) : raw, oldNo: o++, newNo: n++ })
    }
  }
  return out
}
