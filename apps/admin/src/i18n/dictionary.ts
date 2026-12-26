// ---------------------------------------------------------------------------
// Typed i18n dictionary for the officer console CHROME (English / हिंदी / मराठी).
//
// Only UI chrome is localized — nav, titles, table headers, filter labels,
// stat titles, buttons, status/priority badge labels, empty/loading states.
// Grievance CONTENT (scrubbed summaries, audit text) stays as authored.
// ---------------------------------------------------------------------------

import type { GrievanceStatus, Priority, PrivacyMode } from '../lib/types'

export type Lang = 'en' | 'hi' | 'mr'

export const LANGS: { code: Lang; label: string; short: string }[] = [
  { code: 'en', label: 'English', short: 'EN' },
  { code: 'hi', label: 'हिंदी', short: 'हि' },
  { code: 'mr', label: 'मराठी', short: 'मर' },
]

export interface BaseDict {
  app: {
    org: string
    orgLocal: string
    name: string
    console: string
    demoData: string
    demoDataNote: string
  }
  nav: {
    dashboard: string
    grievances: string
    incidents: string
    cases: string
    logs: string
    queue: string
    settings: string
    sectionMain: string
    sectionManage: string
  }
  logs: {
    title: string
    subtitle: string
    eventsToday: string
    aiDecisions: string
    officerActions: string
    actorAll: string
    actorAi: string
    actorOfficer: string
    actionAll: string
    from: string
    to: string
    exportCsv: string
    searchPlaceholder: string
    colWhen: string
    colActor: string
    colAction: string
    colTarget: string
    colDetail: string
    aiSystem: string
    officer: string
    noResults: string
    showingEvents: string
  }
  topbar: {
    searchPlaceholder: string
    language: string
    theme: string
  }
  common: {
    loading: string
    noResults: string
    noResultsHint: string
    back: string
    viewAll: string
    all: string
    showing: string
    results: string
    page: string
    of: string
    prev: string
    next: string
    clearFilters: string
    rowsPerPage: string
    unassigned: string
    yes: string
    no: string
    na: string
  }
  stats: {
    open: string
    inReview: string
    resolved: string
    disputed: string
    humanReviewQueue: string
    slaBreaches: string
    totalGrievances: string
    totalIncidents: string
    closed: string
    resolutionRate: string
    awaitingReview: string
    pastDue: string
  }
  charts: {
    trendTitle: string
    trendSubtitle: string
    submitted: string
    resolvedSeries: string
    categoryBreakdown: string
    departmentBreakdown: string
    recentGrievances: string
    statusMix: string
  }
  table: {
    grv: string
    status: string
    category: string
    department: string
    taluka: string
    priority: string
    humanReview: string
    submitted: string
    updated: string
    actions: string
  }
  filters: {
    title: string
    status: string
    category: string
    department: string
    taluka: string
    priority: string
    humanReviewOnly: string
    search: string
    dateFrom: string
    dateTo: string
  }
  detail: {
    caseDetail: string
    summary: string
    auditTrail: string
    precedents: string
    precedentsHint: string
    incident: string
    partOfIncident: string
    assignedOfficer: string
    slaDue: string
    slaBreached: string
    submittedAt: string
    updatedAt: string
    privacyMode: string
    locality: string
    category: string
    department: string
    urgency: string
    humanReviewRequired: string
    similarity: string
    noAudit: string
    noPrecedents: string
    traceLink: string
    maskedIdentity: string
    actionsTitle: string
    recordedBy: string
  }
  actions: {
    assign: string
    resolve: string
    reopen: string
    close: string
    changePriority: string
    selectOfficer: string
    resolutionNote: string
    resolutionPlaceholder: string
    confirm: string
    cancel: string
    lockedNote: string
    assignTitle: string
    resolveTitle: string
    priorityTitle: string
  }
  incidents: {
    title: string
    subtitle: string
    members: string
    memberCases: string
    cluster: string
    size: string
    created: string
    detailTitle: string
  }
  badges: {
    sensitive: string
    humanReview: string
    aiSystem: string
    officer: string
    identityHidden: string
    slaBreached: string
  }
  settings: {
    title: string
    subtitle: string
    phaseNote: string
    apiMode: string
    demo: string
    live: string
  }
}

// Operational + auth + analytics labels shared across languages (English source;
// the chrome above stays fully localized). Merged into every language dict.
export interface ExtraDict {
  auth: {
    signInTitle: string
    signInSubtitle: string
    username: string
    password: string
    signIn: string
    signingIn: string
    autoSigningIn: string
    failed: string
    demoHint: string
    switchAccount: string
  }
  live: {
    refresh: string
    retry: string
    errorTitle: string
    errorHint: string
    signedInAs: string
    role: string
    department: string
    talukaScope: string
    allTalukas: string
    readOnly: string
    superAdmin: string
    officer: string
    logout: string
    incidentQueue: string
    incidentQueueSub: string
    directLane: string
    directLaneSub: string
    members: string
    expand: string
    collapse: string
    closeIncident: string
    closeIncidentTitle: string
    closeIncidentHint: string
    lane: string
    reasonCode: string
    contextHealth: string
    disputes: string
    assigned: string
    sla: string
    noOpenIncidents: string
    noDirectCases: string
    openCases: string
    resolution: string
    noResolution: string
    draftNote: string
    ragInsight: string
    incidentLinks: string
    noIncidentLinks: string
    confidence: string
    complaint: string
    readOnlyMode: string
    readOnlyNote: string
    resolutionRequired: string
    assignPlaceholder: string
    assignSelf: string
    caseLocked: string
    lockedHint: string
    anonToken: string
    status: string
    suggested: string
  }
  analytics: {
    title: string
    subtitle: string
    readOnlyBanner: string
    volume: string
    totalGrievances: string
    incidents: string
    slaBreaches: string
    degradedVector: string
    postClosureSpikes: string
    disputes: string
    byDepartment: string
    byTaluka: string
    deptTaluka: string
    escalations: string
    queueHealth: string
    department: string
    taluka: string
    count: string
    reason: string
    noData: string
  }
  ops: {
    statusTitle: string
    processingTitle: string
    nextStep: string
    moreTools: string
    technicalDetails: string
    showTechnical: string
    hideTechnical: string
    departmentTask: string
    noTask: string
    taskDue: string
    taskNotes: string
    markInspectionDone: string
    markTaskDone: string
    markDoneConfirm: string
    dispatch: string
    dispatchTitle: string
    dispatchHint: string
    reroute: string
    rerouteTitle: string
    priority: string
    priorityTitle: string
    escalate: string
    escalateTitle: string
    requestEvidence: string
    requestEvidenceTitle: string
    protectedReview: string
    protectedReviewConfirm: string
    closeCase: string
    closeCaseTitle: string
    closeCaseHint: string
    reasonOptional: string
    authority: string
    authorityPlaceholder: string
    notesOptional: string
    evidenceNote: string
    noActions: string
    confirm: string
  }
}

export type Dict = BaseDict & ExtraDict

const extra: ExtraDict = {
  auth: {
    signInTitle: 'Officer sign-in',
    signInSubtitle: 'Sign in to the grievance triage console',
    username: 'Username',
    password: 'Password',
    signIn: 'Sign in',
    signingIn: 'Signing in…',
    autoSigningIn: 'Signing in to the console…',
    failed: 'Sign-in failed. Check the credentials and try again.',
    demoHint: 'Demo officer account is pre-filled for this test console.',
    switchAccount: 'Switch account',
  },
  live: {
    refresh: 'Refresh',
    suggested: 'Suggested',
    retry: 'Retry',
    errorTitle: 'Could not load data',
    errorHint: 'The request to the live backend failed.',
    signedInAs: 'Signed in as',
    role: 'Role',
    department: 'Department',
    talukaScope: 'Taluka scope',
    allTalukas: 'All talukas',
    readOnly: 'Read-only',
    superAdmin: 'Super Admin',
    officer: 'Department officer',
    logout: 'Sign out',
    incidentQueue: 'Incident queue',
    incidentQueueSub: 'Clustered grievances (#INC) in your scope — expand to see member cases',
    directLane: 'Grievance queue',
    directLaneSub: 'Open cases for your department: human queue, AI Agent Lane, protected and disputed',
    members: 'members',
    expand: 'Expand',
    collapse: 'Collapse',
    closeIncident: 'Submit resolution',
    closeIncidentTitle: 'Submit incident resolution',
    closeIncidentHint:
      'Sends eligible cases to their citizens for confirmation. Protected cases and unresolved disputes require individual review.',
    lane: 'Lane',
    reasonCode: 'Reason',
    contextHealth: 'Context',
    disputes: 'Disputes',
    assigned: 'Assigned',
    sla: 'SLA',
    noOpenIncidents: 'No open incidents in your scope.',
    noDirectCases: 'No sensitive or direct-lane cases in your scope.',
    openCases: 'open cases',
    resolution: 'Resolution',
    noResolution: 'No resolution recorded yet.',
    draftNote: 'AI draft note',
    ragInsight: 'Retrieval insight',
    incidentLinks: 'Linked incidents',
    noIncidentLinks: 'No linked incidents.',
    confidence: 'confidence',
    complaint: 'Complaint',
    readOnlyMode: 'Read-only',
    readOnlyNote: 'This account is view-only, so officer actions are disabled.',
    resolutionRequired: 'A resolution note (min. 3 characters) is required.',
    assignPlaceholder: 'Officer username (blank = assign to me)',
    assignSelf: 'Assign to me',
    caseLocked: 'Case locked',
    lockedHint: 'Disputed / reopened cases cannot be bulk-resolved.',
    anonToken: 'Anonymous relay token',
    status: 'Status',
  },
  analytics: {
    title: 'District analytics',
    subtitle: 'Live volume, routing and queue-health metrics',
    readOnlyBanner: 'View-only account. Officer actions are disabled.',
    volume: 'Volume',
    totalGrievances: 'Grievances',
    incidents: 'Incidents',
    slaBreaches: 'SLA breaches',
    degradedVector: 'Degraded vector',
    postClosureSpikes: 'Post-closure spikes',
    disputes: 'Disputes',
    byDepartment: 'By department',
    byTaluka: 'By taluka',
    deptTaluka: 'Department × taluka',
    escalations: 'Escalations by reason',
    queueHealth: 'Outbox queue health',
    department: 'Department',
    taluka: 'Taluka',
    count: 'Count',
    reason: 'Reason code',
    noData: 'No data in range.',
  },
  ops: {
    statusTitle: 'Status',
    processingTitle: 'Processing stage',
    nextStep: 'Next step',
    moreTools: 'More officer tools',
    technicalDetails: 'Technical details',
    showTechnical: 'Show technical details',
    hideTechnical: 'Hide technical details',
    departmentTask: 'Department task',
    noTask: 'No department task created yet.',
    taskDue: 'Due',
    taskNotes: 'Notes',
    markInspectionDone: 'Mark inspection done',
    markTaskDone: 'Mark task done',
    markDoneConfirm: 'Mark this task as done? The citizen is notified to confirm the fix.',
    dispatch: 'Dispatch field team',
    dispatchTitle: 'Dispatch field team',
    dispatchHint: 'Creates a department work order. The responsible department and due date default from the category playbook.',
    reroute: 'Reroute department',
    rerouteTitle: 'Reroute to another department',
    priority: 'Change priority',
    priorityTitle: 'Change priority',
    escalate: 'Escalate',
    escalateTitle: 'Escalate to authority',
    requestEvidence: 'Request evidence',
    requestEvidenceTitle: 'Request evidence',
    protectedReview: 'Start protected review',
    protectedReviewConfirm: 'Open the human-only protected review flow for this case?',
    closeCase: 'Close case (human)',
    closeCaseTitle: 'Close case',
    closeCaseHint: 'Human close path — records the resolution with a human officer as the actor. Required for sensitive / identity-hidden cases.',
    reasonOptional: 'Reason (optional)',
    authority: 'Authority',
    authorityPlaceholder: 'e.g. District Collector',
    notesOptional: 'Notes (optional)',
    evidenceNote: 'What evidence is needed?',
    noActions: 'No officer actions are available for this case right now.',
    confirm: 'Confirm',
  },
}

export const STATUS_LABELS: Record<Lang, Record<GrievanceStatus, string>> = {
  en: {
    SUBMITTED: 'Submitted',
    IN_REVIEW: 'In review',
    WAITING_ON_DEPT: 'With department',
    RESOLVED_PENDING_ACK: 'Awaiting citizen confirmation',
    RESOLVED: 'Resolved',
    DISPUTED: 'Disputed',
    REOPENED: 'Reopened',
    CLOSED: 'Closed',
  },
  hi: {
    SUBMITTED: 'प्रस्तुत',
    IN_REVIEW: 'समीक्षा में',
    WAITING_ON_DEPT: 'विभाग के पास',
    RESOLVED_PENDING_ACK: 'नागरिक की पुष्टि बाकी',
    RESOLVED: 'सुलझाया',
    DISPUTED: 'विवादित',
    REOPENED: 'पुनः खोला',
    CLOSED: 'बंद',
  },
  mr: {
    SUBMITTED: 'सादर',
    IN_REVIEW: 'पुनरावलोकनात',
    WAITING_ON_DEPT: 'विभागाकडे',
    RESOLVED_PENDING_ACK: 'नागरिकाच्या पुष्टीची प्रतीक्षा',
    RESOLVED: 'निराकरण',
    DISPUTED: 'विवादित',
    REOPENED: 'पुन्हा उघडले',
    CLOSED: 'बंद',
  },
}

export const PRIORITY_LABELS: Record<Lang, Record<Priority, string>> = {
  en: { LOW: 'Low', MEDIUM: 'Medium', HIGH: 'High', CRITICAL: 'Critical' },
  hi: { LOW: 'कम', MEDIUM: 'मध्यम', HIGH: 'उच्च', CRITICAL: 'अत्यावश्यक' },
  mr: { LOW: 'कमी', MEDIUM: 'मध्यम', HIGH: 'उच्च', CRITICAL: 'अत्यावश्यक' },
}

export const PRIVACY_LABELS: Record<Lang, Record<PrivacyMode, string>> = {
  en: { ANONYMOUS: 'Anonymous', MASKED_RELAY: 'Masked relay', IDENTIFIED: 'Identified' },
  hi: { ANONYMOUS: 'गुमनाम', MASKED_RELAY: 'मास्क्ड रिले', IDENTIFIED: 'पहचाना गया' },
  mr: { ANONYMOUS: 'निनावी', MASKED_RELAY: 'मास्क्ड रिले', IDENTIFIED: 'ओळख पटलेली' },
}

const en: BaseDict = {
  app: {
    org: 'Nanded Municipal Corporation',
    orgLocal: 'नांदेड महानगरपालिका',
    name: 'Nivaran',
    console: 'Officer Console',
    demoData: 'Demo data',
    demoDataNote: 'Running on bundled seed data — no backend calls. Actions update locally.',
  },
  nav: {
    dashboard: 'Dashboard',
    grievances: 'Grievances',
    incidents: 'Incidents',
    cases: 'Case history',
    logs: 'Activity log',
    queue: 'Review queue',
    settings: 'Settings',
    sectionMain: 'Overview',
    sectionManage: 'Manage',
  },
  logs: {
    title: 'Activity log',
    subtitle: 'Every AI decision and officer action across all grievances — newest first',
    eventsToday: 'Events today',
    aiDecisions: 'AI decisions',
    officerActions: 'Officer actions',
    actorAll: 'All activity',
    actorAi: 'AI system',
    actorOfficer: 'Officers',
    actionAll: 'All actions',
    from: 'From',
    to: 'To',
    exportCsv: 'Export CSV',
    searchPlaceholder: 'Search activity, grievance #, officer…',
    colWhen: 'When',
    colActor: 'Actor',
    colAction: 'Action',
    colTarget: 'Grievance',
    colDetail: 'Detail',
    aiSystem: 'AI system',
    officer: 'Officer',
    noResults: 'No activity matches these filters.',
    showingEvents: 'events',
  },
  topbar: {
    searchPlaceholder: 'Search grievances, categories, talukas…',
    language: 'Language',
    theme: 'Theme',
  },
  common: {
    loading: 'Loading…',
    noResults: 'No grievances found',
    noResultsHint: 'Try adjusting filters or clearing the search.',
    back: 'Back',
    viewAll: 'View all',
    all: 'All',
    showing: 'Showing',
    results: 'results',
    page: 'Page',
    of: 'of',
    prev: 'Previous',
    next: 'Next',
    clearFilters: 'Clear filters',
    rowsPerPage: 'Rows',
    unassigned: 'Unassigned',
    yes: 'Yes',
    no: 'No',
    na: '—',
  },
  stats: {
    open: 'Open (submitted)',
    inReview: 'In review',
    resolved: 'Resolved',
    disputed: 'Disputed',
    humanReviewQueue: 'Human-review queue',
    slaBreaches: 'SLA breaches',
    totalGrievances: 'Total grievances',
    totalIncidents: 'Incidents',
    closed: 'Closed',
    resolutionRate: 'resolution rate',
    awaitingReview: 'awaiting review',
    pastDue: 'past due',
  },
  charts: {
    trendTitle: 'Submissions vs resolutions',
    trendSubtitle: 'Last 14 days',
    submitted: 'Submitted',
    resolvedSeries: 'Resolved',
    categoryBreakdown: 'Top categories',
    departmentBreakdown: 'By department',
    recentGrievances: 'Recent grievances',
    statusMix: 'Status mix',
  },
  table: {
    grv: 'Grievance',
    status: 'Status',
    category: 'Category',
    department: 'Department',
    taluka: 'Taluka',
    priority: 'Priority',
    humanReview: 'Review',
    submitted: 'Submitted',
    updated: 'Updated',
    actions: 'Actions',
  },
  filters: {
    title: 'Filters',
    status: 'Status',
    category: 'Category',
    department: 'Department',
    taluka: 'Taluka',
    priority: 'Priority',
    humanReviewOnly: 'Human review only',
    search: 'Search',
    dateFrom: 'From',
    dateTo: 'To',
  },
  detail: {
    caseDetail: 'Case detail',
    summary: 'Scrubbed summary',
    auditTrail: 'Audit timeline',
    precedents: 'Similar precedents',
    precedentsHint: 'Top-k similar historical cases (RAG)',
    incident: 'Incident',
    partOfIncident: 'Part of incident',
    assignedOfficer: 'Assigned officer',
    slaDue: 'SLA due',
    slaBreached: 'SLA breached',
    submittedAt: 'Submitted',
    updatedAt: 'Last updated',
    privacyMode: 'Privacy',
    locality: 'Locality',
    category: 'Category',
    department: 'Department',
    urgency: 'Priority',
    humanReviewRequired: 'Human review required',
    similarity: 'match',
    noAudit: 'No audit entries yet.',
    noPrecedents: 'No similar precedents found.',
    traceLink: 'View AI trace',
    maskedIdentity: 'Identity masked',
    actionsTitle: 'Officer actions',
    recordedBy: 'by',
  },
  actions: {
    assign: 'Assign',
    resolve: 'Resolve',
    reopen: 'Reopen',
    close: 'Close',
    changePriority: 'Priority',
    selectOfficer: 'Select officer',
    resolutionNote: 'Resolution note',
    resolutionPlaceholder: 'Describe the corrective action taken…',
    confirm: 'Confirm',
    cancel: 'Cancel',
    lockedNote: 'Human review required — auto-close disabled for this category.',
    assignTitle: 'Assign to officer',
    resolveTitle: 'Resolve grievance',
    priorityTitle: 'Change priority',
  },
  incidents: {
    title: 'Incidents',
    subtitle: 'Clustered grievances (#INC) sharing a category and taluka',
    members: 'members',
    memberCases: 'Member cases',
    cluster: 'Cluster',
    size: 'Size',
    created: 'Opened',
    detailTitle: 'Incident detail',
  },
  badges: {
    sensitive: 'Sensitive',
    humanReview: 'Human review',
    aiSystem: 'AI system',
    officer: 'Officer',
    identityHidden: 'Identity hidden',
    slaBreached: 'SLA breached',
  },
  settings: {
    title: 'Settings',
    subtitle: 'Active officer session, department & taluka scope, and RBAC policy locks',
    phaseNote:
      'Department-scoped officer accounts and read-only Super Admin RBAC are enforced server-side via signed bearer tokens.',
    apiMode: 'Data source',
    demo: 'Seed data (demo)',
    live: 'Live admin API',
  },
}

const hi: BaseDict = {
  app: {
    org: 'Nanded Municipal Corporation',
    orgLocal: 'नांदेड महानगरपालिका',
    name: 'निवारण',
    console: 'अधिकारी कंसोल',
    demoData: 'डेमो डेटा',
    demoDataNote: 'बंडल किए गए सीड डेटा पर चल रहा है — कोई बैकएंड कॉल नहीं। कार्य स्थानीय रूप से अपडेट होते हैं।',
  },
  nav: {
    dashboard: 'डैशबोर्ड',
    grievances: 'शिकायतें',
    incidents: 'घटनाएँ',
    cases: 'सभी मामले',
    logs: 'गतिविधि लॉग',
    queue: 'समीक्षा कतार',
    settings: 'सेटिंग्स',
    sectionMain: 'अवलोकन',
    sectionManage: 'प्रबंधन',
  },
  logs: {
    title: 'गतिविधि लॉग',
    subtitle: 'सभी शिकायतों में हर AI निर्णय व अधिकारी कार्रवाई — नवीनतम पहले',
    eventsToday: 'आज की घटनाएँ',
    aiDecisions: 'AI निर्णय',
    officerActions: 'अधिकारी कार्रवाई',
    actorAll: 'सभी गतिविधि',
    actorAi: 'AI सिस्टम',
    actorOfficer: 'अधिकारी',
    actionAll: 'सभी कार्रवाई',
    from: 'से',
    to: 'तक',
    exportCsv: 'CSV निर्यात',
    searchPlaceholder: 'गतिविधि, शिकायत #, अधिकारी खोजें…',
    colWhen: 'कब',
    colActor: 'कर्ता',
    colAction: 'कार्रवाई',
    colTarget: 'शिकायत',
    colDetail: 'विवरण',
    aiSystem: 'AI सिस्टम',
    officer: 'अधिकारी',
    noResults: 'इन फ़िल्टर से कोई गतिविधि मेल नहीं खाती।',
    showingEvents: 'घटनाएँ',
  },
  topbar: {
    searchPlaceholder: 'शिकायतें, श्रेणियाँ, तालुका खोजें…',
    language: 'भाषा',
    theme: 'थीम',
  },
  common: {
    loading: 'लोड हो रहा है…',
    noResults: 'कोई शिकायत नहीं मिली',
    noResultsHint: 'फ़िल्टर बदलें या खोज साफ़ करें।',
    back: 'वापस',
    viewAll: 'सभी देखें',
    all: 'सभी',
    showing: 'दिखा रहे हैं',
    results: 'परिणाम',
    page: 'पृष्ठ',
    of: 'का',
    prev: 'पिछला',
    next: 'अगला',
    clearFilters: 'फ़िल्टर साफ़ करें',
    rowsPerPage: 'पंक्तियाँ',
    unassigned: 'असाइन नहीं',
    yes: 'हाँ',
    no: 'नहीं',
    na: '—',
  },
  stats: {
    open: 'खुली (प्रस्तुत)',
    inReview: 'समीक्षा में',
    resolved: 'सुलझाई गई',
    disputed: 'विवादित',
    humanReviewQueue: 'मानव-समीक्षा कतार',
    slaBreaches: 'SLA उल्लंघन',
    totalGrievances: 'कुल शिकायतें',
    totalIncidents: 'घटनाएँ',
    closed: 'बंद',
    resolutionRate: 'समाधान दर',
    awaitingReview: 'समीक्षा शेष',
    pastDue: 'समय-सीमा पार',
  },
  charts: {
    trendTitle: 'प्रस्तुतियाँ बनाम निराकरण',
    trendSubtitle: 'पिछले 14 दिन',
    submitted: 'प्रस्तुत',
    resolvedSeries: 'सुलझाई गई',
    categoryBreakdown: 'शीर्ष श्रेणियाँ',
    departmentBreakdown: 'विभाग अनुसार',
    recentGrievances: 'हाल की शिकायतें',
    statusMix: 'स्थिति मिश्रण',
  },
  table: {
    grv: 'शिकायत',
    status: 'स्थिति',
    category: 'श्रेणी',
    department: 'विभाग',
    taluka: 'तालुका',
    priority: 'प्राथमिकता',
    humanReview: 'समीक्षा',
    submitted: 'प्रस्तुत',
    updated: 'अद्यतन',
    actions: 'कार्य',
  },
  filters: {
    title: 'फ़िल्टर',
    status: 'स्थिति',
    category: 'श्रेणी',
    department: 'विभाग',
    taluka: 'तालुका',
    priority: 'प्राथमिकता',
    humanReviewOnly: 'केवल मानव समीक्षा',
    search: 'खोज',
    dateFrom: 'से',
    dateTo: 'तक',
  },
  detail: {
    caseDetail: 'केस विवरण',
    summary: 'साफ़ किया गया सारांश',
    auditTrail: 'ऑडिट समयरेखा',
    precedents: 'समान पूर्व-मामले',
    precedentsHint: 'शीर्ष समान ऐतिहासिक मामले (RAG)',
    incident: 'घटना',
    partOfIncident: 'घटना का हिस्सा',
    assignedOfficer: 'नियुक्त अधिकारी',
    slaDue: 'SLA नियत',
    slaBreached: 'SLA उल्लंघन',
    submittedAt: 'प्रस्तुत',
    updatedAt: 'अंतिम अद्यतन',
    privacyMode: 'गोपनीयता',
    locality: 'इलाका',
    category: 'श्रेणी',
    department: 'विभाग',
    urgency: 'प्राथमिकता',
    humanReviewRequired: 'मानव समीक्षा आवश्यक',
    similarity: 'मेल',
    noAudit: 'अभी तक कोई ऑडिट प्रविष्टि नहीं।',
    noPrecedents: 'कोई समान पूर्व-मामला नहीं मिला।',
    traceLink: 'AI ट्रेस देखें',
    maskedIdentity: 'पहचान छिपाई गई',
    actionsTitle: 'अधिकारी कार्य',
    recordedBy: 'द्वारा',
  },
  actions: {
    assign: 'असाइन करें',
    resolve: 'सुलझाएँ',
    reopen: 'पुनः खोलें',
    close: 'बंद करें',
    changePriority: 'प्राथमिकता',
    selectOfficer: 'अधिकारी चुनें',
    resolutionNote: 'निराकरण टिप्पणी',
    resolutionPlaceholder: 'की गई सुधारात्मक कार्रवाई का वर्णन करें…',
    confirm: 'पुष्टि करें',
    cancel: 'रद्द करें',
    lockedNote: 'मानव समीक्षा आवश्यक — इस श्रेणी के लिए ऑटो-क्लोज़ अक्षम।',
    assignTitle: 'अधिकारी को असाइन करें',
    resolveTitle: 'शिकायत सुलझाएँ',
    priorityTitle: 'प्राथमिकता बदलें',
  },
  incidents: {
    title: 'घटनाएँ',
    subtitle: 'एक श्रेणी व तालुका साझा करने वाली क्लस्टर शिकायतें (#INC)',
    members: 'सदस्य',
    memberCases: 'सदस्य केस',
    cluster: 'क्लस्टर',
    size: 'आकार',
    created: 'खोला गया',
    detailTitle: 'घटना विवरण',
  },
  badges: {
    sensitive: 'संवेदनशील',
    humanReview: 'मानव समीक्षा',
    aiSystem: 'AI सिस्टम',
    officer: 'अधिकारी',
    identityHidden: 'पहचान छिपी',
    slaBreached: 'SLA उल्लंघन',
  },
  settings: {
    title: 'सेटिंग्स',
    subtitle: 'सक्रिय अधिकारी सत्र, विभाग व तालुका दायरा, और RBAC नीति लॉक',
    phaseNote:
      'विभाग-आधारित अधिकारी खाते और रीड-ओनली सुपर एडमिन RBAC सर्वर-साइड पर बियरर टोकन द्वारा लागू हैं।',
    apiMode: 'डेटा स्रोत',
    demo: 'सीड डेटा (डेमो)',
    live: 'लाइव एडमिन API',
  },
}

const mr: BaseDict = {
  app: {
    org: 'Nanded Municipal Corporation',
    orgLocal: 'नांदेड महानगरपालिका',
    name: 'निवारण',
    console: 'अधिकारी कन्सोल',
    demoData: 'डेमो डेटा',
    demoDataNote: 'बंडल केलेल्या सीड डेटावर चालू आहे — बॅकएंड कॉल नाहीत. क्रिया स्थानिक पातळीवर अपडेट होतात.',
  },
  nav: {
    dashboard: 'डॅशबोर्ड',
    grievances: 'तक्रारी',
    incidents: 'घटना',
    cases: 'सर्व प्रकरणे',
    logs: 'क्रियाकलाप नोंद',
    queue: 'पुनरावलोकन रांग',
    settings: 'सेटिंग्ज',
    sectionMain: 'आढावा',
    sectionManage: 'व्यवस्थापन',
  },
  logs: {
    title: 'क्रियाकलाप नोंद',
    subtitle: 'सर्व तक्रारींमधील प्रत्येक AI निर्णय व अधिकारी कृती — नवीनतम प्रथम',
    eventsToday: 'आजच्या घटना',
    aiDecisions: 'AI निर्णय',
    officerActions: 'अधिकारी कृती',
    actorAll: 'सर्व क्रियाकलाप',
    actorAi: 'AI सिस्टम',
    actorOfficer: 'अधिकारी',
    actionAll: 'सर्व कृती',
    from: 'पासून',
    to: 'पर्यंत',
    exportCsv: 'CSV निर्यात',
    searchPlaceholder: 'क्रियाकलाप, तक्रार #, अधिकारी शोधा…',
    colWhen: 'केव्हा',
    colActor: 'कर्ता',
    colAction: 'कृती',
    colTarget: 'तक्रार',
    colDetail: 'तपशील',
    aiSystem: 'AI सिस्टम',
    officer: 'अधिकारी',
    noResults: 'या फिल्टरशी कोणताही क्रियाकलाप जुळत नाही.',
    showingEvents: 'घटना',
  },
  topbar: {
    searchPlaceholder: 'तक्रारी, श्रेणी, तालुका शोधा…',
    language: 'भाषा',
    theme: 'थीम',
  },
  common: {
    loading: 'लोड होत आहे…',
    noResults: 'कोणतीही तक्रार आढळली नाही',
    noResultsHint: 'फिल्टर बदला किंवा शोध साफ करा.',
    back: 'मागे',
    viewAll: 'सर्व पहा',
    all: 'सर्व',
    showing: 'दाखवत आहे',
    results: 'निकाल',
    page: 'पृष्ठ',
    of: 'पैकी',
    prev: 'मागील',
    next: 'पुढील',
    clearFilters: 'फिल्टर साफ करा',
    rowsPerPage: 'ओळी',
    unassigned: 'नियुक्त नाही',
    yes: 'होय',
    no: 'नाही',
    na: '—',
  },
  stats: {
    open: 'खुल्या (सादर)',
    inReview: 'पुनरावलोकनात',
    resolved: 'निराकरण',
    disputed: 'विवादित',
    humanReviewQueue: 'मानवी-पुनरावलोकन रांग',
    slaBreaches: 'SLA उल्लंघने',
    totalGrievances: 'एकूण तक्रारी',
    totalIncidents: 'घटना',
    closed: 'बंद',
    resolutionRate: 'निराकरण दर',
    awaitingReview: 'पुनरावलोकन बाकी',
    pastDue: 'मुदत उलटली',
  },
  charts: {
    trendTitle: 'सादर विरुद्ध निराकरण',
    trendSubtitle: 'मागील 14 दिवस',
    submitted: 'सादर',
    resolvedSeries: 'निराकरण',
    categoryBreakdown: 'शीर्ष श्रेणी',
    departmentBreakdown: 'विभागानुसार',
    recentGrievances: 'अलीकडील तक्रारी',
    statusMix: 'स्थिती मिश्रण',
  },
  table: {
    grv: 'तक्रार',
    status: 'स्थिती',
    category: 'श्रेणी',
    department: 'विभाग',
    taluka: 'तालुका',
    priority: 'प्राधान्य',
    humanReview: 'पुनरावलोकन',
    submitted: 'सादर',
    updated: 'अद्ययावत',
    actions: 'क्रिया',
  },
  filters: {
    title: 'फिल्टर',
    status: 'स्थिती',
    category: 'श्रेणी',
    department: 'विभाग',
    taluka: 'तालुका',
    priority: 'प्राधान्य',
    humanReviewOnly: 'फक्त मानवी पुनरावलोकन',
    search: 'शोध',
    dateFrom: 'पासून',
    dateTo: 'पर्यंत',
  },
  detail: {
    caseDetail: 'प्रकरण तपशील',
    summary: 'साफ केलेला सारांश',
    auditTrail: 'ऑडिट कालरेषा',
    precedents: 'समान पूर्व-प्रकरणे',
    precedentsHint: 'शीर्ष समान ऐतिहासिक प्रकरणे (RAG)',
    incident: 'घटना',
    partOfIncident: 'घटनेचा भाग',
    assignedOfficer: 'नियुक्त अधिकारी',
    slaDue: 'SLA देय',
    slaBreached: 'SLA उल्लंघन',
    submittedAt: 'सादर',
    updatedAt: 'शेवटचे अद्ययावत',
    privacyMode: 'गोपनीयता',
    locality: 'परिसर',
    category: 'श्रेणी',
    department: 'विभाग',
    urgency: 'प्राधान्य',
    humanReviewRequired: 'मानवी पुनरावलोकन आवश्यक',
    similarity: 'जुळणी',
    noAudit: 'अद्याप ऑडिट नोंदी नाहीत.',
    noPrecedents: 'समान पूर्व-प्रकरण आढळले नाही.',
    traceLink: 'AI ट्रेस पहा',
    maskedIdentity: 'ओळख लपवली',
    actionsTitle: 'अधिकारी क्रिया',
    recordedBy: 'द्वारे',
  },
  actions: {
    assign: 'नियुक्त करा',
    resolve: 'निराकरण करा',
    reopen: 'पुन्हा उघडा',
    close: 'बंद करा',
    changePriority: 'प्राधान्य',
    selectOfficer: 'अधिकारी निवडा',
    resolutionNote: 'निराकरण टीप',
    resolutionPlaceholder: 'केलेल्या सुधारात्मक कृतीचे वर्णन करा…',
    confirm: 'निश्चित करा',
    cancel: 'रद्द करा',
    lockedNote: 'मानवी पुनरावलोकन आवश्यक — या श्रेणीसाठी ऑटो-क्लोज बंद.',
    assignTitle: 'अधिकाऱ्याला नियुक्त करा',
    resolveTitle: 'तक्रार निराकरण करा',
    priorityTitle: 'प्राधान्य बदला',
  },
  incidents: {
    title: 'घटना',
    subtitle: 'एक श्रेणी व तालुका सामायिक करणाऱ्या क्लस्टर तक्रारी (#INC)',
    members: 'सदस्य',
    memberCases: 'सदस्य प्रकरणे',
    cluster: 'क्लस्टर',
    size: 'आकार',
    created: 'उघडले',
    detailTitle: 'घटना तपशील',
  },
  badges: {
    sensitive: 'संवेदनशील',
    humanReview: 'मानवी पुनरावलोकन',
    aiSystem: 'AI सिस्टम',
    officer: 'अधिकारी',
    identityHidden: 'ओळख लपवली',
    slaBreached: 'SLA उल्लंघन',
  },
  settings: {
    title: 'सेटिंग्ज',
    subtitle: 'सक्रिय अधिकारी सत्र, विभाग व तालुका मर्यादा, आणि RBAC धोरण लॉक',
    phaseNote:
      'विभाग-आधारित अधिकारी खाती आणि रीड-ओन्ली सुपर अ‍ॅडमिन RBAC सर्व्हर-साइडवर बेअरर टोकनद्वारे लागू आहेत.',
    apiMode: 'डेटा स्रोत',
    demo: 'सीड डेटा (डेमो)',
    live: 'लाइव्ह अ‍ॅडमिन API',
  },
}

export const DICTIONARIES: Record<Lang, Dict> = {
  en: { ...en, ...extra },
  hi: { ...hi, ...extra },
  mr: { ...mr, ...extra },
}
