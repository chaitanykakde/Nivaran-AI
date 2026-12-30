import { useEffect, useId, useRef } from 'react'
import { ArrowRight, CheckCircle2, Layers3, ShieldCheck, Wrench, X } from 'lucide-react'
import { componentGuide, type ComponentId } from './componentGuide'
import type { TelemetryEvent } from './types'

export function ComponentGuideDialog({ id, title, caseId, events, trigger, onClose }: {
  id: ComponentId; title: string; caseId?: string; events: TelemetryEvent[]; trigger: HTMLButtonElement; onClose: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const headingId = useId()
  const guide = componentGuide[id]
  const latest = [...events].reverse().find(event => guide.matches(event) &&
    !(id === 'closed' && caseId?.startsWith('INC-') && event.kind === 'grievance.feedback.confirm'))
  useEffect(() => {
    const element = dialog.current
    trigger.focus({ preventScroll: true })
    element?.showModal()
    return () => element?.close()
  }, [trigger])

  return <dialog ref={dialog} className="workflow-guide" aria-labelledby={headingId}
    onClose={event => {
      if (!event.currentTarget.open) {
        onClose()
        // Give the browser a paint after removing the modal from the top layer.
        requestAnimationFrame(() => requestAnimationFrame(() => {
          if (trigger.isConnected) trigger.focus({ preventScroll: true })
        }))
      }
    }}
    onClick={event => { if (event.target === event.currentTarget) event.currentTarget.close() }}>
    <div className="workflow-guide-content">
      <header className="workflow-guide-header">
        <div><h2 id={headingId}>{title}</h2><p>{guide.responsibility}</p></div>
        <button type="button" className="workflow-guide-close" aria-label="Close component guide" onClick={() => dialog.current?.close()}>
          <X aria-hidden="true" size={24} />
        </button>
      </header>
      <ol className="workflow-guide-steps" aria-label="How it works">
        {guide.steps.map((step, index) => <li key={step}>{step}{index < 2 && <ArrowRight aria-hidden="true" size={22} />}</li>)}
      </ol>
      <section className="workflow-guide-case" aria-label="Selected case event">
        <header><h3><CheckCircle2 size={22} aria-hidden="true" /> Latest recorded action</h3>{caseId && <span>{caseId}</span>}</header>
        <p>{latest?.summary ?? (caseId ? 'No action is recorded here at this point in the workflow.' : 'Open a grievance to see its recorded action here.')}</p>
        {latest && <div className="workflow-guide-event-meta">
          <time dateTime={latest.occurred_at}>{new Date(latest.occurred_at).toLocaleString()}</time>
          {latest.verdict && <span>{latest.verdict.replace(/_/g, ' ')}</span>}
          {latest.model && <span>{latest.model}</span>}
        </div>}
      </section>
      <div className="workflow-guide-columns">
        <section><h3><Wrench size={22} aria-hidden="true" /> Tools and actions</h3><ul>{guide.tools.map(item => <li key={item}>{item}</li>)}</ul></section>
        <section><h3><ShieldCheck size={22} aria-hidden="true" /> Safeguards</h3><ul>{guide.safeguards.map(item => <li key={item}>{item}</li>)}</ul></section>
      </div>
      <section className="workflow-guide-stack"><h3><Layers3 size={22} aria-hidden="true" /> Tech stack</h3>
        <ul>{guide.stack.map(item => <li key={item}>{item}</li>)}</ul>
      </section>
    </div>
  </dialog>
}
