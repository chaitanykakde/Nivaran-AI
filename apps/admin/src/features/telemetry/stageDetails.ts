import { ClipboardCheck, FileText, History, MessageCircle, Route, ShieldCheck, Wrench } from 'lucide-react'
import type { Stage } from './types'

export const stageDetails = {
  INTAKE: { title: 'Understand the complaint', detail: 'Ask the current policy questions and confirm the report.', icon: MessageCircle },
  ENRICHMENT: { title: 'Check similar cases', detail: 'Look for related reports and past resolutions.', icon: History },
  POLICY: { title: 'Choose who should handle it', detail: 'Apply current department, deadline, privacy and human-review rules.', icon: ShieldCheck },
  PLANNER: { title: 'Plan the work', detail: 'Decide what needs to happen and who should do it.', icon: Route },
  OPERATIONS: { title: 'Carry out the work', detail: 'Duty Officer carries out the work; Supervisor and Senior Officer take over when needed.', icon: Wrench },
  JUDGE: { title: 'Check the result', detail: 'Check proof against Agent 1’s checklist; visual passes wait for Addressal approval.', icon: ClipboardCheck },
  CITIZEN: { title: 'Ask the citizen', detail: 'Close the case when the citizen confirms, or reopen it if disputed.', icon: FileText },
} satisfies Record<Stage, { title: string; detail: string; icon: typeof Route }>
