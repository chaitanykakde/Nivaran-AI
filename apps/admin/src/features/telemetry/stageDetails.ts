import { ClipboardCheck, FileText, History, MessageCircle, Route, ShieldCheck, Wrench } from 'lucide-react'
import type { Stage } from './types'

export const stageDetails = {
  INTAKE: { title: 'Understand the complaint', detail: 'Ask for missing details and confirm the report.', icon: MessageCircle },
  ENRICHMENT: { title: 'Check similar cases', detail: 'Look for related reports and past resolutions.', icon: History },
  POLICY: { title: 'Choose who should handle it', detail: 'Check safety rules before sending the case to AI or an officer.', icon: ShieldCheck },
  PLANNER: { title: 'Plan the work', detail: 'Decide what needs to happen and who should do it.', icon: Route },
  OPERATIONS: { title: 'Carry out the work', detail: 'Track the work order and any recorded notifications.', icon: Wrench },
  JUDGE: { title: 'Check the result', detail: 'Review the completion note or evidence against the work order.', icon: ClipboardCheck },
  CITIZEN: { title: 'Ask the citizen', detail: 'Close the case when the citizen confirms, or reopen it if disputed.', icon: FileText },
} satisfies Record<Stage, { title: string; detail: string; icon: typeof Route }>
