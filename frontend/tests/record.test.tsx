import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { splitRecord } from '../src/lib/record'
import { RecordLine } from '../src/components/RecordLine'
import { hitTest, layoutBands } from '../src/lib/ghost'
import type { FieldDef } from '../src/types'

const f = (name: string, offset: number, length: number): FieldDef =>
  ({ name, kind: 'alnum', offset, length, digits: 0, scale: 0, signed: false, pic: `X(${length})`, line: 1, max: null, values: [] })

// OUT-REC of banking: STATUS 0..1, REASON 2..4, BAL 5..16, FEE 17..25, INTEREST 26..36
const OUT = [f('OUT-STATUS', 0, 2), f('OUT-REASON', 2, 3), f('OUT-BAL', 5, 12), f('OUT-FEE', 17, 9), f('OUT-INTEREST', 26, 11)]

describe('splitRecord', () => {
  it('splits a real OUT-REC line at field boundaries', () => {
    const line = 'OK   +0000100008900000000000000000089'
    expect(line.length).toBe(37)
    const { segments, rest } = splitRecord(line, OUT)
    expect(segments.map((s) => s.text)).toEqual(['OK', '   ', '+00001000089', '000000000', '00000000089'])
    expect(segments.map((s) => s.text).join('')).toBe(line)
    expect(rest).toBe('')
  })
  it('sorts fields by offset regardless of input order', () => {
    const { segments } = splitRecord('ABCDEF', [f('B', 3, 3), f('A', 0, 3)])
    expect(segments.map((s) => s.field.name)).toEqual(['A', 'B'])
  })
  it('keeps trailing bytes beyond the layout and tolerates short lines', () => {
    expect(splitRecord('ABCDEFGH', [f('A', 0, 3)]).rest).toBe('DEFGH')
    expect(splitRecord('AB', [f('A', 0, 3), f('B', 3, 2)]).segments.map((s) => s.text)).toEqual(['AB', ''])
  })
})

describe('RecordLine', () => {
  it('renders one span per field and flags differing fields', () => {
    const { container } = render(<RecordLine line={'OK   +0000100008900000000000000000089'} fields={OUT} label="COBOL" differing={['OUT-BAL']} />)
    expect(container.querySelectorAll('[data-field]')).toHaveLength(5)
    const bal = container.querySelector('[data-field="OUT-BAL"]') as HTMLElement
    expect(bal.textContent).toBe('+00001000089')
    expect(bal.style.borderBottom).toContain('rgb(255, 90, 60)')
  })
})

describe('ghost canvas layout', () => {
  const rows = [['boundary', 0, null], ['boundary', 1, 0], ['sweep', 0, null], ['boundary', 2, 1]] as (string | number | null)[][]
  it('groups visible rows by origin and hit-tests back to row indices', () => {
    const { bands } = layoutBands(rows, () => true, 200)
    expect(bands.map((b) => [b.origin, b.indices])).toEqual([['boundary', [0, 1, 3]], ['sweep', [2]]])
    const b = bands[0]
    expect(hitTest(bands, 4 + 6 * 1 + 1, b.y0 + 1)).toBe(1)
    expect(hitTest(bands, 4 + 6 * 5, b.y0 + 1)).toBeNull()
  })
  it('respects the visibility predicate', () => {
    const { bands } = layoutBands(rows, (r) => r[1] !== 0, 200)
    expect(bands).toHaveLength(1)
    expect(bands[0].indices).toEqual([1, 3])
  })
})
