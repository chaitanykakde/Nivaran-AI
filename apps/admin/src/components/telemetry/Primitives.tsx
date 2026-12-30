import { useEffect, useState } from 'react'
import { animate, motion, useReducedMotion } from 'framer-motion'

export const stageLabels: Record<string, string> = {
  INTAKE: 'Intake', EMBEDDING: 'Embeddings', STT: 'Voice transcription',
  POLICY_SHIELD: 'Policy Shield', AGENT_1_PLANNER: 'Agent 1 · Planner',
  PHOTO_PRECHECK: 'Photo pre-check', AGENT_2_JUDGE: 'Agent 2 · Judge',
  SLA_WATCHDOG: 'SLA watchdog', NOTICE_COLLECTOR: 'Notice collector',
}

export function NumberTicker({ value, format }: { value: number | null; format: (n: number) => string }) {
  const [current, setCurrent] = useState(value ?? 0)
  const reduced = useReducedMotion()
  useEffect(() => {
    if (value == null) return
    if (reduced) { setCurrent(value); return }
    const animation = animate(0, value, { type: 'spring', duration: .45, bounce: 0, onUpdate: setCurrent })
    return () => animation.stop()
  }, [value, reduced])
  return <span>{value == null ? '—' : format(current)}</span>
}

export function AnimatedPipelineBeam({ stats, selected, onSelect, money }: {
  stats: {stage: string; p50_latency_ms: number | null; total_cost_inr: number | null}[];
  selected: string; onSelect: (stage: string) => void; money: (n: number | null) => string;
}) {
  const reduced = useReducedMotion()
  return <div className="usage-pipeline" aria-label="Pipeline stages">
    {['INTAKE','EMBEDDING','POLICY_SHIELD','AGENT_1_PLANNER','PHOTO_PRECHECK','AGENT_2_JUDGE'].map((stage, i) => {
      const metric = stats.find(item => item.stage === stage)
      return <div key={stage} className="usage-pipeline-step">
        {i > 0 && <div className="usage-beam" aria-hidden>{!reduced && metric && <motion.i animate={{x: ['-100%', '250%']}}
          transition={{duration: 1.7, repeat: Infinity, ease: 'linear', delay: i * .2}} />}</div>}
        <button type="button" aria-pressed={selected === stage} onClick={() => onSelect(stage)}>
          <strong>{stageLabels[stage]}</strong>
          <span>{metric ? `p50 ${Math.round(metric.p50_latency_ms ?? 0)} ms · ${money(metric.total_cost_inr)}` : 'No observations'}</span>
        </button>
      </div>
    })}
  </div>
}
