import { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useRef, useState, type ReactNode } from 'react'
import { api, errMsg, STREAM_EVENT_TYPES } from './api'
import { foldEvents, initialPipeline, type PipelineState } from './lib/pipeline'
import type { NecroEvent, ProgramDetail, ProgramSummary, RunMode, RunSummary } from './types'

type StreamStatus = 'idle' | 'connecting' | 'streaming' | 'finished' | 'error'

interface RunState {
  runId: string | null
  programId: string | null
  events: NecroEvent[]
  pipeline: PipelineState
  status: StreamStatus
  error: string | null
}

type Action =
  | { t: 'reset'; runId: string | null; programId: string | null; status: StreamStatus }
  | { t: 'append'; evs: NecroEvent[] }
  | { t: 'status'; status: StreamStatus; error?: string | null }

const initialRun: RunState = { runId: null, programId: null, events: [], pipeline: initialPipeline(), status: 'idle', error: null }

function runReducer(s: RunState, a: Action): RunState {
  switch (a.t) {
    case 'reset':
      return { ...initialRun, runId: a.runId, programId: a.programId, status: a.status }
    case 'append': {
      const have = new Set(s.events.map((e) => e.seq))
      const fresh = a.evs.filter((e) => !have.has(e.seq))
      if (!fresh.length) return s
      const events = [...s.events, ...fresh].sort((x, y) => x.seq - y.seq)
      // Fold from scratch: late-arriving lower-seq events (stream reconcile) must not be lost.
      return { ...s, events, pipeline: foldEvents(events) }
    }
    case 'status':
      return { ...s, status: a.status, error: a.error ?? null }
  }
}

interface Ctx {
  programs: ProgramSummary[] | null
  programsError: string | null
  refreshPrograms: () => Promise<void>
  programId: string | null
  setProgramId: (id: string) => void
  detail: ProgramDetail | null
  detailError: string | null
  detailLoading: boolean
  runs: RunSummary[] | null
  runsError: string | null
  refreshRuns: () => Promise<void>
  run: RunState
  startRun: (mode: RunMode) => Promise<void>
  loadRun: (id: string) => Promise<void>
  /** Run selected for Ghost / Repair / Report screens. */
  activeRunId: string | null
}

const StoreCtx = createContext<Ctx | null>(null)

export function StoreProvider({ children }: { children: ReactNode }) {
  const [programs, setPrograms] = useState<ProgramSummary[] | null>(null)
  const [programsError, setProgramsError] = useState<string | null>(null)
  const [programId, setProgramId] = useState<string | null>(null)
  const [detail, setDetail] = useState<ProgramDetail | null>(null)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [runs, setRuns] = useState<RunSummary[] | null>(null)
  const [runsError, setRunsError] = useState<string | null>(null)
  const [run, dispatch] = useReducer(runReducer, initialRun)
  const esRef = useRef<EventSource | null>(null)
  const lastSeqRef = useRef(0)

  const refreshPrograms = useCallback(async () => {
    try {
      const p = await api.programs()
      setPrograms(p)
      setProgramsError(null)
      setProgramId((cur) => cur ?? p[0]?.id ?? null)
    } catch (e) {
      setProgramsError(errMsg(e))
    }
  }, [])

  const refreshRuns = useCallback(async () => {
    try {
      setRuns(await api.runs())
      setRunsError(null)
    } catch (e) {
      setRunsError(errMsg(e))
    }
  }, [])

  useEffect(() => { void refreshPrograms(); void refreshRuns() }, [refreshPrograms, refreshRuns])

  useEffect(() => {
    if (!programId) return
    let alive = true
    setDetailLoading(true)
    setDetail(null)
    api.program(programId)
      .then((d) => { if (alive) { setDetail(d); setDetailError(null) } })
      .catch((e) => { if (alive) setDetailError(errMsg(e)) })
      .finally(() => { if (alive) setDetailLoading(false) })
    return () => { alive = false }
  }, [programId])

  const closeStream = useCallback(() => { esRef.current?.close(); esRef.current = null }, [])
  useEffect(() => closeStream, [closeStream])

  const subscribe = useCallback((runId: string) => {
    closeStream()
    const es = new EventSource(`/api/runs/${runId}/stream?after=${lastSeqRef.current}`)
    esRef.current = es
    const onEvent = (m: MessageEvent) => {
      try {
        const ev = JSON.parse(m.data) as NecroEvent
        lastSeqRef.current = Math.max(lastSeqRef.current, ev.seq)
        dispatch({ t: 'append', evs: [ev] })
        if (ev.type === 'run_finished') {
          es.close()
          dispatch({ t: 'status', status: 'finished' })
          // Reconcile: pick up anything with an event name the stream listener did not know about.
          api.events(runId, 0).then((all) => dispatch({ t: 'append', evs: all })).catch(() => {})
          void refreshRuns()
        }
      } catch { /* malformed frame ignored */ }
    }
    for (const t of STREAM_EVENT_TYPES) es.addEventListener(t, onEvent as EventListener)
    es.onopen = () => dispatch({ t: 'status', status: 'streaming' })
    es.onerror = () => {
      // EventSource reconnects by itself; surface it without discarding state.
      if (es.readyState === EventSource.CLOSED) dispatch({ t: 'status', status: 'error', error: 'Event stream closed unexpectedly.' })
      else dispatch({ t: 'status', status: 'connecting' })
    }
  }, [closeStream, refreshRuns])

  const startRun = useCallback(async (mode: RunMode) => {
    if (!programId) return
    closeStream()
    lastSeqRef.current = 0
    dispatch({ t: 'reset', runId: null, programId, status: 'connecting' })
    try {
      const { run_id } = await api.startRun(programId, mode)
      dispatch({ t: 'reset', runId: run_id, programId, status: 'connecting' })
      subscribe(run_id)
      void refreshRuns()
    } catch (e) {
      dispatch({ t: 'status', status: 'error', error: errMsg(e) })
    }
  }, [programId, closeStream, subscribe, refreshRuns])

  const loadRun = useCallback(async (id: string) => {
    closeStream()
    lastSeqRef.current = 0
    try {
      const [meta, evs] = await Promise.all([api.run(id), api.events(id, 0)])
      setProgramId(meta.program_id)
      dispatch({ t: 'reset', runId: id, programId: meta.program_id, status: 'connecting' })
      dispatch({ t: 'append', evs })
      if (evs.length) lastSeqRef.current = evs[evs.length - 1].seq
      const done = foldEvents(evs).finished !== null
      if (done) dispatch({ t: 'status', status: 'finished' })
      else subscribe(id)
    } catch (e) {
      dispatch({ t: 'status', status: 'error', error: errMsg(e) })
    }
  }, [closeStream, subscribe])

  const value = useMemo<Ctx>(() => ({
    programs, programsError, refreshPrograms, programId, setProgramId, detail, detailError, detailLoading,
    runs, runsError, refreshRuns, run, startRun, loadRun, activeRunId: run.runId,
  }), [programs, programsError, refreshPrograms, programId, detail, detailError, detailLoading, runs, runsError, refreshRuns, run, startRun, loadRun])

  return <StoreCtx.Provider value={value}>{children}</StoreCtx.Provider>
}

export function useStore(): Ctx {
  const c = useContext(StoreCtx)
  if (!c) throw new Error('useStore outside StoreProvider')
  return c
}
