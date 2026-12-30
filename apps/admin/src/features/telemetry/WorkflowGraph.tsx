import { useEffect, useId, useRef, useState } from 'react'
import {
  BaseEdge, EdgeLabelRenderer, Handle, MarkerType, Position, ReactFlow,
  type Edge, type EdgeProps, type Node, type NodeProps,
} from '@xyflow/react'
import { useReducedMotion } from 'framer-motion'
import {
  Bot, Check, CircleCheck, ClipboardCheck, Database, GitBranch, HardHat, Info, Lock,
  MessageCircle, Radio, RotateCcw, UserRoundCheck,
} from 'lucide-react'
import { ComponentGuideDialog } from './ComponentGuideDialog'
import type { Stage, TelemetryEvent } from './types'
import '@xyflow/react/dist/style.css'

const height = 714
const nodesById = {
  intake: { title: 'Intake Agent', component: 'Citizen report', stage: 'INTAKE', icon: MessageCircle, y: 20 },
  memory: { title: 'Case Memory', component: 'Related cases', stage: 'ENRICHMENT', icon: Database, y: 95 },
  router: { title: 'Policy checks', component: 'Current guidelines', stage: 'POLICY', icon: GitBranch, y: 170 },
  planner: { title: 'Agent 1', component: 'Plan or answer', stage: 'PLANNER', icon: Bot, y: 253 },
  officer: { title: 'Addressal Officer', component: 'Human review', stage: 'PLANNER', icon: UserRoundCheck, y: 253 },
  department: { title: 'Duty Officer', stage: 'OPERATIONS', icon: HardHat, y: 334 },
  judge: { title: 'Completion Judge', stage: 'JUDGE', icon: ClipboardCheck, y: 409 },
  approval: { title: 'Addressal approval', component: 'When required', stage: 'JUDGE', icon: UserRoundCheck, y: 484 },
  citizen: { title: 'Citizen Decision', stage: 'CITIZEN', icon: MessageCircle, y: 565 },
  closed: { title: 'Case Closed', stage: 'CITIZEN', icon: CircleCheck, y: 646 },
} satisfies Record<string, { title: string; component?: string; stage: Stage; icon: typeof Bot; y: number }>

type NodeId = keyof typeof nodesById
type DiagramNode = Node<{
  id: NodeId; state: 'active' | 'visited' | 'waiting'; selected: boolean; locked: boolean
  onSelect: (stage: Stage) => void
  onInfo: (id: NodeId, trigger: HTMLButtonElement) => void
}, 'component'>

function ComponentNode({ data }: NodeProps<DiagramNode>) {
  const definition = nodesById[data.id]
  const { title, icon: Icon, stage } = definition
  return <>
    <Handle type="target" position={Position.Top} isConnectable={false} />
    {data.id === 'router' && <Handle type="target" id="dispute" position={Position.Right} isConnectable={false} />}
    {data.id === 'department' && <Handle type="target" id="revision" position={Position.Left} isConnectable={false} />}
    <div className="telemetry-node-wrap">
      <button type="button" className={'telemetry-node ' + data.state}
        aria-pressed={data.selected} aria-current={data.state === 'active' ? 'step' : undefined}
        onClick={() => data.onSelect(stage)}>
        <span className="telemetry-node-icon">{data.locked ? <Lock size={18} /> : <Icon size={18} />}</span>
        <span className="telemetry-node-copy">
          {'component' in definition && <small>{definition.component}</small>}
          <strong>{title}</strong>
        </span>
        {data.state !== 'waiting' && <span className="telemetry-node-status" aria-hidden="true">
          {data.state === 'visited' || data.id === 'closed' ? <Check size={15} /> : <Radio size={15} />}
        </span>}
      </button>
      <button type="button" className="telemetry-node-info nodrag nopan" aria-label={`About ${title}`}
        aria-haspopup="dialog" onClick={event => data.onInfo(data.id, event.currentTarget)}>
        <Info size={17} aria-hidden="true" />
      </button>
    </div>
    <Handle type="source" position={Position.Bottom} isConnectable={false} />
    {data.id === 'citizen' && <Handle type="source" id="dispute" position={Position.Right} isConnectable={false} />}
    {data.id === 'judge' && <Handle type="source" id="revision" position={Position.Left} isConnectable={false} />}
  </>
}

type ReturnEdge = Edge<{ rail: number; label: string; active: boolean }, 'returnPath'>

function ReturnPath({ id, sourceX, sourceY, targetX, targetY, data, markerEnd, style }: EdgeProps<ReturnEdge>) {
  if (!data) return null
  const { rail, label, active } = data
  const direction = rail > sourceX ? 1 : -1
  const radius = 8
  const inner = rail - direction * radius
  const path = `M ${sourceX} ${sourceY} H ${inner} Q ${rail} ${sourceY} ${rail} ${sourceY - radius} V ${targetY + radius} Q ${rail} ${targetY} ${inner} ${targetY} H ${targetX}`
  return <>
    <BaseEdge id={id} path={path} markerEnd={markerEnd} style={style} />
    <EdgeLabelRenderer><span className={'telemetry-return-label ' + (active ? 'active' : '')}
      style={{ left: rail, top: (sourceY + targetY) / 2 }}>{label}</span></EdgeLabelRenderer>
  </>
}

const nodeTypes = { component: ComponentNode }
const edgeTypes = { returnPath: ReturnPath }
const flags: Record<string, string> = {
  LOCKED: 'Protected case', DEGRADED: 'Limited automation', DISPUTE_REOPEN: 'Returned for review',
}

export function WorkflowGraph({ activeStage, visited, flag, lane, revision, reopened, addressalReview, noticeResolution, humanApproved, confirmed, filterStage, onFilter, caseId, events, onOpenGuide }: {
  activeStage: Stage | null; visited: Set<Stage>; flag: string | null; lane: 'AI' | 'HUMAN' | null
  revision: boolean; reopened: boolean; addressalReview: boolean; confirmed: boolean; filterStage: Stage | ''; onFilter: (stage: Stage) => void
  noticeResolution: boolean; humanApproved: boolean
  caseId?: string; events?: TelemetryEvent[]; onOpenGuide?: () => void
}) {
  const reduced = useReducedMotion()
  const flowId = useId()
  const canvas = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [guide, setGuide] = useState<{ id: NodeId; caseId?: string; events: TelemetryEvent[]; trigger: HTMLButtonElement }>()
  function openGuide(id: NodeId, trigger: HTMLButtonElement) {
    onOpenGuide?.()
    setGuide({ id, caseId, events: events ?? [], trigger })
  }
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    if (canvas.current) observer.observe(canvas.current)
    return () => observer.disconnect()
  }, [])

  const mainWidth = Math.min(218, width - 80)
  const laneWidth = Math.min(166, (width - 80) / 2)
  const nodes: DiagramNode[] = (Object.keys(nodesById) as NodeId[]).map(id => {
    const { stage, y } = nodesById[id]
    const branch = id === 'planner' || id === 'officer' || id === 'approval'
    const matchesLane = id === 'planner' ? lane === 'AI' : lane === 'HUMAN'
    const nodeWidth = branch ? laneWidth : mainWidth
    const x = (width - nodeWidth) / 2 + (branch ? (laneWidth + 18) / 2 * (id === 'planner' ? -1 : 1) : 0)
    let state: DiagramNode['data']['state'] = 'waiting'
    if (id === 'approval') state = addressalReview ? 'active' : humanApproved ? 'visited' : 'waiting'
    else if (addressalReview && id === 'judge') state = 'visited'
    else if (id === 'closed') state = confirmed ? 'active' : 'waiting'
    else if (id === 'citizen' && confirmed) state = 'visited'
    else if (!branch || matchesLane) {
      if (activeStage === stage) state = 'active'
      else if (visited.has(stage)) state = 'visited'
    }
    return {
      id, type: 'component', position: { x, y }, style: { width: nodeWidth }, focusable: false,
      data: { id, state, locked: flag === 'LOCKED' && id === 'router', selected: filterStage === stage, onSelect: onFilter, onInfo: openGuide },
    }
  })

  const nodeStates = new Map(nodes.map(node => [node.id, node.data.state]))
  function forward(source: NodeId, target: NodeId, selected = true): Edge {
    const current = selected && nodeStates.get(target) === 'active'
    const traversed = selected && nodeStates.get(target) !== 'waiting'
    const stroke = current ? '#1f7960' : traversed ? '#7b9f8d' : '#b7c7ba'
    return {
      id: source + '-' + target, source, target, type: 'smoothstep',
      animated: current && !reduced && !confirmed, focusable: false,
      markerEnd: { type: MarkerType.ArrowClosed, color: stroke, width: 16, height: 16 },
      style: { stroke, strokeWidth: current ? 2.4 : 1.5, opacity: selected ? 1 : 0.65 },
    }
  }
  function loop(source: NodeId, target: NodeId, id: string, label: string, rail: number, active: boolean): ReturnEdge {
    const stroke = active ? '#a25c20' : '#98ac9d'
    return {
      id, source, target, sourceHandle: id, targetHandle: id, type: 'returnPath', focusable: false,
      animated: active && !reduced, data: { rail, label, active },
      markerEnd: { type: MarkerType.ArrowClosed, color: stroke, width: 15, height: 15 },
      style: { stroke, strokeWidth: active ? 2.4 : 1.3, strokeDasharray: '4 4' },
    }
  }
  const edges = [
    forward('intake', 'memory'), forward('memory', 'router'),
    forward('router', 'planner', lane === 'AI'), forward('router', 'officer', lane === 'HUMAN'),
    forward('planner', 'department', lane === 'AI' && !noticeResolution), forward('officer', 'department', lane === 'HUMAN'),
    forward('department', 'judge'),
    ...(addressalReview || humanApproved
      ? [forward('judge', 'approval'), forward('approval', 'citizen')]
      : [forward('judge', 'citizen', !noticeResolution)]),
    ...(noticeResolution ? [forward('planner', 'citizen')] : []),
    forward('citizen', 'closed'),
    loop('judge', 'department', 'revision', 'Retry work', 21, revision),
    loop('citizen', 'router', 'dispute', 'Dispute', width - 21, reopened),
  ]

  return <><section className="telemetry-panel telemetry-graph" aria-label="Grievance workflow">
    <header><div><h2>System workflow</h2><p>{confirmed ? 'Resolution confirmed by the citizen' : addressalReview ? 'Waiting for Addressal review' : activeStage === 'CITIZEN' ? 'Waiting for citizen confirmation' : activeStage === 'JUDGE' ? 'Waiting for the Completion Judge' : activeStage === 'OPERATIONS' ? (revision ? 'Waiting for revised work' : 'Waiting for department action') : activeStage === 'PLANNER' && lane === 'HUMAN' ? 'With the Addressal Officer for review' : 'Intake to closure'}</p></div>
      {flag && <span className="telemetry-pill warning"><RotateCcw size={13} />{flags[flag] ?? flag}</span>}</header>
    <div className="telemetry-graph-canvas" ref={canvas} style={{ height }}>
      {width > 160 && <ReactFlow id={flowId} nodes={nodes} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes}
        minZoom={1} maxZoom={1} nodesDraggable={false} nodesConnectable={false} elementsSelectable={false}
        panOnDrag={false} zoomOnScroll={false} zoomOnDoubleClick={false} zoomOnPinch={false}
        proOptions={{ hideAttribution: true }} />}
    </div>
  </section>
    {guide && <ComponentGuideDialog {...guide} title={nodesById[guide.id].title} onClose={() => setGuide(undefined)} />}
  </>
}
