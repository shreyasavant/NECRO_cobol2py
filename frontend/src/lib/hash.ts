import { useEffect, useState } from 'react'

export const ROUTES = ['chamber', 'lab', 'ghost', 'repair', 'report'] as const
export type Route = (typeof ROUTES)[number]

export function parseHash(h: string): Route {
  const r = h.replace(/^#\/?/, '').split(/[/?]/)[0]
  return (ROUTES as readonly string[]).includes(r) ? (r as Route) : 'chamber'
}

export function useRoute(): [Route, (r: Route) => void] {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash))
  useEffect(() => {
    const on = () => setRoute(parseHash(window.location.hash))
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return [route, (r) => { window.location.hash = `/${r}` }]
}
