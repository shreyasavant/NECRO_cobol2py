import { formatMetric, prettyKey } from '../lib/format'

export function MetricCell({ name, value }: { name: string; value: unknown }) {
  const f = formatMetric(name, value)
  return (
    <div className="border border-line bg-black/30 px-3 py-2 rounded-sm" data-testid={`metric-${name}`}>
      <div className="label">{prettyKey(name)}</div>
      <div
        className={`text-xl mt-0.5 break-all ${f.missing ? 'text-ink-dim cursor-help' : 'text-phos-dim'}`}
        title={f.title}
        aria-label={f.missing ? `${prettyKey(name)}: ${f.title}` : undefined}
        tabIndex={f.missing ? 0 : undefined}
      >
        {f.text}
      </div>
    </div>
  )
}
