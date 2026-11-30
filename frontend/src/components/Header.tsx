import { useEffect, useState } from 'react'
import { api, errMsg } from '../api'
import type { Health } from '../types'
import { ROUTES, type Route } from '../lib/hash'

const NAV: Record<Route, string> = { chamber: 'Resurrection Chamber', lab: 'Dual Execution Lab', ghost: 'Ghost Detector', repair: 'Repair Console', report: 'Report' }

export function HealthBadge() {
  const [h, setH] = useState<Health | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => {
    let alive = true
    const tick = () => api.health().then((x) => { if (alive) { setH(x); setErr(null) } }).catch((e) => { if (alive) { setH(null); setErr(errMsg(e)) } })
    tick()
    const t = setInterval(tick, 15000)
    return () => { alive = false; clearInterval(t) }
  }, [])
  if (err) return <span role="status" className="border border-ghost/70 text-[#ff9a86] px-2 py-1 rounded-sm text-[11px]" title={err}>● BACKEND OFFLINE</span>
  if (!h) return <span role="status" className="border border-line text-ink-dim px-2 py-1 rounded-sm text-[11px]">● checking backend…</span>
  const docker = h.sandbox === 'docker'
  return (
    <span
      role="status"
      data-testid="health-badge"
      title={`${h.sandbox_note}\n${h.cobc ?? 'cobc not found'}`}
      className={`border px-2 py-1 rounded-sm text-[11px] cursor-help ${docker ? 'border-phos-dim/70 text-phos-dim' : 'border-amber/70 text-amber'}`}
    >
      ● {h.status.toUpperCase()} · sandbox: {docker ? 'DOCKER (isolated)' : `${h.sandbox.toUpperCase()} FALLBACK (weaker than Docker)`}
      {h.cobc ? ` · ${h.cobc.replace(/^cobc \(GnuCOBOL\) /, 'GnuCOBOL ')}` : ' · cobc missing'}
    </span>
  )
}

export function Header({ route, onNav }: { route: Route; onNav: (r: Route) => void }) {
  return (
    <header className="border-b border-line bg-panel/80 backdrop-blur sticky top-0 z-40">
      <div className="max-w-[1500px] mx-auto px-4 py-3 flex flex-wrap items-center gap-x-6 gap-y-2 justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-[0.35em] text-amber hover-flicker" style={{ textShadow: '0 0 14px rgba(255,176,0,.45)' }}>NECRO</h1>
          <p className="text-ink-dim text-[12px]">Bring dead code back to life. Prove it still behaves the same.</p>
        </div>
        <HealthBadge />
      </div>
      <nav aria-label="Screens" className="max-w-[1500px] mx-auto px-4 flex gap-1 overflow-x-auto">
        {ROUTES.map((r) => (
          <a
            key={r}
            href={`#/${r}`}
            onClick={(e) => { e.preventDefault(); onNav(r) }}
            aria-current={route === r ? 'page' : undefined}
            className={`px-3 py-2 text-[12px] uppercase tracking-wider whitespace-nowrap border-b-2 transition-colors ${route === r ? 'border-amber text-amber' : 'border-transparent text-ink-dim hover:text-ink'}`}
          >
            {NAV[r]}
          </a>
        ))}
      </nav>
    </header>
  )
}
