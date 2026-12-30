import type { TelemetryEvent } from './types'

type Guide = {
  responsibility: string
  steps: [string, string, string]
  tools: string[]
  safeguards: string[]
  stack: string[]
  matches: (event: TelemetryEvent) => boolean
}

export const componentGuide = {
  intake: {
    responsibility: 'Turn a citizen’s report into a grievance ready for review.',
    steps: ['Hear the issue', 'Collect missing details', 'Confirm filing'],
    tools: ['Ask follow-up questions', 'Request a location or optional photos'],
    safeguards: ['Treat complaint text as untrusted input', 'Require citizen approval before filing'],
    stack: ['LangGraph · intake workflow', 'DeepSeek · language model', 'FastAPI · citizen API'],
    matches: event => event.stage === 'INTAKE',
  },
  memory: {
    responsibility: 'Find related reports and bring relevant past cases into view.',
    steps: ['Compare reports', 'Group matching incidents', 'Retrieve precedents'],
    tools: ['Search similar cases', 'Compare location and category before grouping'],
    safeguards: ['Keep protected grievances isolated', 'Treat retrieved text as reference material'],
    stack: ['Gemini · embeddings', 'PostgreSQL + pgvector · case search', 'Python · enrichment worker'],
    matches: event => event.stage === 'ENRICHMENT',
  },
  router: {
    responsibility: 'Choose who handles the case using the active policy.',
    steps: ['Read current policy', 'Check protection rules', 'Choose AI or human'],
    tools: ['Read versioned policies and local rules', 'Record the lane and rule applied'],
    safeguards: ['Route protected cases to human review', 'Apply deterministic rules'],
    stack: ['Python · policy evaluator', 'PostgreSQL · policy snapshots'],
    matches: event => event.stage === 'POLICY',
  },
  planner: {
    responsibility: 'Turn an eligible case into a work plan or an answer supported by an official notice.',
    steps: ['Read case context', 'Choose a permitted action', 'Record the decision'],
    tools: ['Create a department work order', 'Cite an eligible notice or hand off to Addressal'],
    safeguards: ['Check notice validity and relevance', 'Enforce policy before applying the decision'],
    stack: ['DeepSeek · planning model', 'Python · planner worker', 'PostgreSQL · work orders'],
    matches: event => event.kind.startsWith('planner.') || event.kind === 'INCIDENT_PLANNER_REQUESTED',
  },
  officer: {
    responsibility: 'Review cases that need human judgment and decide who should act.',
    steps: ['Review the case', 'Choose the owner', 'Assign or record a decision'],
    tools: ['Assign or return work', 'Review AI-handled cases and take over when needed'],
    safeguards: ['Enforce role and case permissions', 'Record reasons for officer actions'],
    stack: ['React · Addressal desk', 'FastAPI · officer actions', 'PostgreSQL · audit trail'],
    matches: event => ['officer.incident_dispatch', 'officer.incident_transfer', 'officer.incident_takeover',
      'officer.incident_direct_resolution', 'officer.incident_resolution_reopened'].includes(event.kind),
  },
  department: {
    responsibility: 'Carry out the assigned work and submit what was done.',
    steps: ['Accept work', 'Complete the task', 'Submit evidence'],
    tools: ['View work orders, dependencies and deadlines', 'Submit a completion note and any required photos'],
    safeguards: ['Limit work to the assigned department', 'Require fresh proof when evidence rules call for it'],
    stack: ['React · Duty Officer desk', 'FastAPI · work orders', 'PostgreSQL · submission history'],
    matches: event => event.stage === 'OPERATIONS' && (event.kind.startsWith('officer.work_order') ||
      event.kind.startsWith('work_order.') || ['officer.atr_proof_uploaded', 'WORK_ORDER_SUBMITTED'].includes(event.kind) ||
      (event.kind === 'portal.status' && event.transition === 'WAITING_ON_DEPT')),
  },
  judge: {
    responsibility: 'Check the submitted work against the case and its evidence requirements.',
    steps: ['Check the submission', 'Assess required proof', 'Pass, request changes or refer'],
    tools: ['Review completion notes against the checklist', 'Check photo reuse and location consistency when applicable'],
    safeguards: ['Send uncertain evidence for human review', 'Keep a record of rejected submissions'],
    stack: ['DeepSeek · evidence assessment', 'Python · proof checks and Judge worker', 'PostgreSQL · verdict history'],
    matches: event => event.stage === 'JUDGE' && event.kind !== 'judge.addressal_review' && event.kind !== 'portal.status',
  },
  approval: {
    responsibility: 'Let Addressal review evidence and approve the resolution when policy requires it.',
    steps: ['Read the Judge’s findings', 'Review the supporting proof', 'Approve or request more work'],
    tools: ['Review notes and evidence', 'Approve the resolution or send work back'],
    safeguards: ['Require officer authorization', 'Keep the review and decision in the audit trail'],
    stack: ['React · Addressal desk', 'FastAPI · approval controls', 'PostgreSQL · audit trail'],
    matches: event => ['judge.addressal_review', 'officer.incident_approve_resolution'].includes(event.kind),
  },
  citizen: {
    responsibility: 'Give the citizen the outcome and a way to confirm or dispute it.',
    steps: ['Read the outcome', 'Confirm or dispute', 'Record the response'],
    tools: ['Track by account or private receipt', 'Send feedback on the proposed resolution'],
    safeguards: ['Verify case ownership or the private receipt', 'Keep silence separate from consent'],
    stack: ['React · citizen tracking', 'FastAPI · feedback API', 'PostgreSQL · case history'],
    matches: event => event.kind.startsWith('grievance.feedback.') ||
      (event.kind === 'portal.status' && event.transition === 'RESOLVED_PENDING_ACK'),
  },
  closed: {
    responsibility: 'Record the completed grievance and preserve its history for review.',
    steps: ['Record confirmation', 'Close the grievance', 'Preserve the audit history'],
    tools: ['Show final status and recorded events', 'Support authorized reopening with a reason'],
    safeguards: ['Keep earlier evidence and decisions', 'Record any reopening in the case history'],
    stack: ['FastAPI · case lifecycle', 'PostgreSQL · status and audit history', 'SSE · workflow updates'],
    matches: event => event.kind === 'grievance.feedback.confirm' ||
      (event.kind === 'portal.status' && event.transition === 'CLOSED'),
  },
} satisfies Record<string, Guide>

export type ComponentId = keyof typeof componentGuide
