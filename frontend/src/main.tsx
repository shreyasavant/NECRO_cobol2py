import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { MotionConfig } from 'framer-motion'
import '@xyflow/react/dist/style.css'
import './index.css'
import { App } from './App'
import { StoreProvider } from './store'
import { PublicApp } from './public/PublicApp'
import type { PublicConfig } from './public/papi'

/** The server decides the mode: /api/config exists only in public demo mode. */
function Root() {
  const [mode, setMode] = useState<{ kind: 'loading' } | { kind: 'public'; config: PublicConfig } | { kind: 'lab' }>({ kind: 'loading' })
  useEffect(() => {
    fetch('/api/config')
      .then(async (r) => (r.ok ? setMode({ kind: 'public', config: (await r.json()) as PublicConfig }) : setMode({ kind: 'lab' })))
      .catch(() => setMode({ kind: 'lab' }))
  }, [])
  if (mode.kind === 'loading') return <div className="p-6 text-ink-dim">Loading NECRO…</div>
  if (mode.kind === 'public') return <PublicApp config={mode.config} />
  return <StoreProvider><App /></StoreProvider>
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <Root />
    </MotionConfig>
  </StrictMode>,
)
