import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { MetricCell } from '../src/components/MetricCell'
import { formatMetric, NOT_AVAILABLE } from '../src/lib/format'

describe('formatMetric', () => {
  it('renders null/undefined as an em dash, never 0', () => {
    for (const v of [null, undefined]) {
      const f = formatMetric('mutation_detection_rate', v)
      expect(f).toEqual({ text: '—', missing: true, title: NOT_AVAILABLE })
    }
  })
  it('keeps a real zero as 0', () => {
    expect(formatMetric('final_dev_mismatches', 0)).toMatchObject({ text: '0', missing: false })
  })
  it('formats ratios as percentages and integers with separators', () => {
    expect(formatMetric('business_invariant_coverage', 1).text).toBe('100.0%')
    expect(formatMetric('tests_generated_total', 46412).text).toBe('46,412')
  })
})

describe('MetricCell', () => {
  it('shows — with a tooltip for null metrics', () => {
    render(<MetricCell name="estimated_cost_usd" value={null} />)
    const el = screen.getByText('—')
    expect(el).toHaveAttribute('title', 'not available for this run')
    expect(screen.queryByText('0')).toBeNull()
  })
  it('shows the value when present', () => {
    render(<MetricCell name="heldout_mismatches" value={0} />)
    expect(screen.getByText('0')).toBeInTheDocument()
  })
})

import { formatMetric as fm2 } from '../src/lib/format'
import { describe as d2, it as i2, expect as e2 } from 'vitest'
d2('rate detection', () => {
  i2('does not treat counts whose names contain "rate" as percentages', () => {
    e2(fm2('tests_generated_total', 0).text).toBe('0')
    e2(fm2('mutation_detection_rate', 0.919).text).toBe('91.9%')
    e2(fm2('business_invariant_coverage', 1).text).toBe('100.0%')
  })
})
