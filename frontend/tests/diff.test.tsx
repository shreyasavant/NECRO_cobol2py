import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { parseUnifiedDiff } from '../src/lib/diff'
import { DiffView } from '../src/components/DiffView'

const DIFF = `--- a/impl.py
+++ b/impl.py
@@ -5,5 +5,4 @@
 keep
-from decimal import ROUND_HALF_EVEN
 from decimal import ROUND_HALF_UP
@@ -17,5 +16,5 @@
-    return x.quantize(CENT, rounding=ROUND_HALF_EVEN)
+    return x.quantize(CENT, rounding=ROUND_HALF_UP)
`

describe('parseUnifiedDiff', () => {
  it('classifies lines and tracks line numbers', () => {
    const l = parseUnifiedDiff(DIFF)
    expect(l.map((x) => x.kind)).toEqual(['meta', 'meta', 'hunk', 'ctx', 'del', 'ctx', 'hunk', 'del', 'add'])
    expect(l[3]).toMatchObject({ oldNo: 5, newNo: 5 })
    expect(l[4]).toMatchObject({ oldNo: 6, newNo: null, text: 'from decimal import ROUND_HALF_EVEN' })
    expect(l[5]).toMatchObject({ oldNo: 7, newNo: 6 })
    expect(l[7]).toMatchObject({ oldNo: 17, newNo: null })
    expect(l[8]).toMatchObject({ oldNo: null, newNo: 16 })
  })
  it('does not treat --- / +++ headers as removals/additions', () => {
    expect(parseUnifiedDiff('--- a\n+++ b\n').every((x) => x.kind === 'meta')).toBe(true)
  })
  it('returns nothing for an empty diff', () => {
    expect(parseUnifiedDiff('')).toEqual([]) // '' splits to [''] then pops the trailing empty line
  })
})

describe('DiffView', () => {
  it('renders additions and deletions with distinguishing data attributes', () => {
    const { container } = render(<DiffView diff={DIFF} />)
    expect(container.querySelectorAll('[data-kind="add"]')).toHaveLength(1)
    expect(container.querySelectorAll('[data-kind="del"]')).toHaveLength(2)
    expect(screen.getByLabelText('Unified diff')).toBeInTheDocument()
  })
  it('shows a message for an empty diff', () => {
    render(<DiffView diff="" />)
    expect(screen.getByText('Empty diff.')).toBeInTheDocument()
  })
})
