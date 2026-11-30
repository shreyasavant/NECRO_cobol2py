import { useMemo } from 'react'
import { Background, Controls, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps } from '@xyflow/react'
import { motion } from 'framer-motion'
import { STAGES, type NodeState, type NodeStatus, type PipelineState } from '../lib/pipeline'
import { nodeLines, STAGE_TITLE } from '../lib/nodeDetails'
import type { StageName } from '../types'

const STATUS_STYLE: Record<NodeStatus, { border: string; text: string; dot: string; label: string }> = {
  idle: { border: '#2a322d', text: '#9aa69f', dot: '#3b4a41', label: 'idle' },
  running: { border: '#ffb000', text: '#ffb000', dot: '#ffb000', label: 'running' },
  done: { border: '#33ff6688', text: '#5fd583', dot: '#33ff66', label: 'done' },
  failed: { border: '#ff5a3c', text: '#ff9a86', dot: '#ff5a3c', label: 'failed' },
}

type StageData = { stage: StageName; node: NodeState; [k: string]: unknown }

function StageNode({ data }: NodeProps<Node<StageData>>) {
  const { stage, node } = data
  const st = STATUS_STYLE[node.status]
  const lines = nodeLines(stage, node)
  return (
    <motion.div
      layout={false}
      animate={{ borderColor: st.border }}
      transition={{ duration: 0.3 }}
      className={`w-[170px] bg-panel border rounded-sm px-2.5 py-2 ${node.status === 'running' ? 'running-glow' : ''}`}
      style={{ borderColor: st.border }}
      data-testid={`node-${stage}`}
      data-status={node.status}
    >
      <Handle type="target" position={Position.Left} id="l" style={{ opacity: 0 }} />
      <Handle type="source" position={Position.Right} id="r" style={{ opacity: 0 }} />
      <Handle type="target" position={Position.Top} id="t" style={{ opacity: 0 }} />
      <Handle type="source" position={Position.Bottom} id="b" style={{ opacity: 0 }} />
      <Handle type="target" position={Position.Bottom} id="bt" style={{ opacity: 0, left: '70%' }} />
      <Handle type="source" position={Position.Top} id="ts" style={{ opacity: 0, left: '70%' }} />
      <div className="flex items-center justify-between gap-1">
        <span className="text-[12px] font-bold" style={{ color: st.text }}>{STAGE_TITLE[stage]}</span>
        <span aria-hidden style={{ color: st.dot }}>●</span>
      </div>
      <div className="text-[10px] uppercase tracking-wider" style={{ color: st.text }}>
        {st.label}{node.starts > 1 ? ` ×${node.starts}` : ''}
      </div>
      {lines.length > 0 && (
        <ul className="mt-1 text-[10.5px] text-ink-dim leading-4 break-words">
          {lines.map((l, i) => <li key={i}>{l}</li>)}
        </ul>
      )}
    </motion.div>
  )
}

const nodeTypes = { stage: StageNode }
const POS: Record<StageName, [number, number]> = {
  LEGACY: [0, 0], ARCHAEOLOGY: [210, 0], SPECIFICATION: [420, 0], RESURRECTION: [630, 0],
  TESTING: [840, 0], VALIDATION: [1050, 0], AUDIT: [1260, 0], REPAIR: [945, 190],
}
const E = (id: string, source: StageName, target: StageName, sh: string, th: string, extra: Partial<Edge> = {}): Edge => ({
  id, source, target, sourceHandle: sh, targetHandle: th, markerEnd: { type: MarkerType.ArrowClosed, color: '#3b4a41' }, ...extra,
})

export function PipelineGraph({ pipeline }: { pipeline: PipelineState }) {
  const nodes = useMemo<Node<StageData>[]>(() => STAGES.map((stage) => ({
    id: stage, type: 'stage', position: { x: POS[stage][0], y: POS[stage][1] }, data: { stage, node: pipeline.nodes[stage] },
    draggable: false, connectable: false,
  })), [pipeline.nodes])
  const edges = useMemo<Edge[]>(() => {
    const live = (s: StageName) => pipeline.nodes[s].status === 'running'
    return [
      E('e1', 'LEGACY', 'ARCHAEOLOGY', 'r', 'l', { animated: live('ARCHAEOLOGY') }),
      E('e2', 'ARCHAEOLOGY', 'SPECIFICATION', 'r', 'l', { animated: live('SPECIFICATION') }),
      E('e3', 'SPECIFICATION', 'RESURRECTION', 'r', 'l', { animated: live('RESURRECTION') }),
      E('e4', 'RESURRECTION', 'TESTING', 'r', 'l', { animated: live('TESTING') }),
      E('e5', 'TESTING', 'VALIDATION', 'r', 'l', { animated: live('VALIDATION'), label: 'dev suite passed' }),
      E('e6', 'VALIDATION', 'AUDIT', 'r', 'l', { animated: live('AUDIT') }),
      E('e7', 'TESTING', 'REPAIR', 'b', 'l', { animated: live('REPAIR'), label: 'mismatches' }),
      E('e8', 'REPAIR', 'TESTING', 'ts', 'bt', { animated: live('TESTING') && pipeline.nodes.REPAIR.starts > 0, label: 're-test' }),
    ].map((e) => ({ ...e, labelStyle: { fill: '#9aa69f', fontSize: 10 }, labelBgStyle: { fill: '#0d0f0e' } }))
  }, [pipeline.nodes])

  return (
    <div>
      <div className="h-[340px] border border-line rounded-sm bg-black/20" data-testid="pipeline-graph">
        <ReactFlow
          nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.08 }}
          nodesDraggable={false} nodesConnectable={false} elementsSelectable={false} zoomOnScroll={false} preventScrolling={false}
          minZoom={0.2} aria-label="Resurrection pipeline"
        >
          <Background color="#1a211d" gap={24} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      {/* Text equivalent of the graph for screen readers. */}
      <ul className="sr-only" aria-label="Pipeline stage status">
        {STAGES.map((s) => <li key={s}>{STAGE_TITLE[s]}: {pipeline.nodes[s].status}</li>)}
      </ul>
    </div>
  )
}
