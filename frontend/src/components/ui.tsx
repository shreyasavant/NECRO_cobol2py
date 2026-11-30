import type { ReactNode } from 'react'

export function Panel({ title, right, children, className = '', id }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; id?: string }) {
  return (
    <section className={`panel ${className}`} aria-labelledby={id}>
      {(title || right) && (
        <header className="flex items-center justify-between gap-2 px-3 py-2 border-b border-line">
          <h2 id={id} className="panel-title">{title}</h2>
          {right}
        </header>
      )}
      <div className="p-3">{children}</div>
    </section>
  )
}

export function ErrorBox({ children, title = 'Error' }: { children: ReactNode; title?: string }) {
  return (
    <div role="alert" className="border border-ghost/60 bg-ghost/10 text-[#ffb3a5] px-3 py-2 rounded-sm whitespace-pre-wrap break-words">
      <strong className="uppercase tracking-wider text-[11px]">{title}: </strong>{children}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="text-ink-dim italic py-4 text-center">{children}</p>
}

export function Loading({ label = 'Loading' }: { label?: string }) {
  return <p role="status" className="text-ink-dim py-4 text-center">{label}…</p>
}

export function SeededBanner({ label = 'SEEDED DEMONSTRATION SCENARIO', text }: { label?: string; text: string }) {
  return (
    <div role="note" className="border border-amber/70 bg-amber/10 px-3 py-2 rounded-sm shadow-amber">
      <div className="text-amber font-bold tracking-widest text-[12px]">{label}</div>
      <p className="text-[#e8d6a8] mt-1">{text}</p>
    </div>
  )
}

export function Badge({ tone = 'dim', children, title }: { tone?: 'dim' | 'amber' | 'green' | 'red' | 'violet'; children: ReactNode; title?: string }) {
  const c = {
    dim: 'border-line text-ink-dim', amber: 'border-amber/60 text-amber', green: 'border-phos-dim/60 text-phos-dim',
    red: 'border-ghost/70 text-[#ff9a86]', violet: 'border-[#b48cff]/70 text-[#c9adff]',
  }[tone]
  return <span title={title} className={`inline-block border px-1.5 py-0.5 rounded-sm text-[11px] uppercase tracking-wider ${c}`}>{children}</span>
}

export function Mono({ children }: { children: ReactNode }) {
  return <code className="bg-black/40 px-1 rounded-sm break-all">{children}</code>
}

export function short(hash: unknown, n = 12): string {
  return typeof hash === 'string' ? hash.slice(0, n) : '—'
}
