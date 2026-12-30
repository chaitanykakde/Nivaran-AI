import { test, expect, type Page } from '@playwright/test';

const id = 'GRV-2026-000053';
const route = { stage: 'POLICY', kind: 'ROUTE_READY' };
const ai = { stage: 'POLICY', kind: 'INCIDENT_PLANNER_REQUESTED', verdict: 'AI_LANE' };

async function open(page: Page, status: string, events: Record<string, unknown>[], caseId = id) {
  await page.route('**/api/public/telemetry/**', request => {
    const path = new URL(request.request().url()).pathname;
    if (path.endsWith('/recent')) return request.fulfill({ json: { cases: [] } });
    if (path.endsWith('/stream')) return request.fulfill({ contentType: 'text/event-stream', body: 'retry: 60000\n\n' });
    return request.fulfill({ json: {
      case: { id: caseId, incident_id: null, status, shielded: false, taluka: null, landmark: null, cluster_count: 1,
        sla_deadline: null, submitted_at: null, trace_url: null },
      high_water: String(events.length), next_cursor: null,
      events: events.map((event, index) => ({ version: 1, event_id: String(index + 1), case_id: caseId,
        occurred_at: `2026-12-30T01:0${index}:00Z`, actor: 'SYSTEM', summary: 'Recorded', transition: null, model: null,
        confidence: null, policy_rule: null, verdict: null, precedent_ids: [], retrieval: null, channel: null,
        dispatch_status: null, ...event })),
    } });
  });
  await page.goto((process.env.ADMIN_TEST_URL || 'http://127.0.0.1:5174') + '/public/telemetry/' + caseId);
  return page.getByRole('region', { name: 'Grievance workflow' });
}

const cases: [string, string, Record<string, unknown>[], RegExp][] = [
  ['waiting case whose work event is missing', 'WAITING_ON_DEPT', [ai, route], /Duty Officer/],
  ['reviewed case after a policy update', 'IN_REVIEW',
    [ai, { stage: 'POLICY', kind: 'officer.incident_resolution_reopened', transition: 'DISPUTE_REOPEN' }, route], /Addressal Officer/],
  ['disputed case', 'DISPUTED',
    [ai, { stage: 'CITIZEN', kind: 'grievance.feedback.dispute', transition: 'DISPUTE_REOPEN' }, route], /Addressal Officer/],
  ['reopened case', 'REOPENED',
    [ai, { stage: 'POLICY', kind: 'officer.incident_resolution_reopened', transition: 'DISPUTE_REOPEN' }, route], /Addressal Officer/],
  ['Agent 1 handoff', 'SUBMITTED', [ai, { stage: 'PLANNER', kind: 'planner.apply', verdict: 'handoff_to_human' }], /Addressal Officer/],
  ['transfer back from a department', 'IN_REVIEW',
    [ai, { stage: 'OPERATIONS', kind: 'work_order.assigned', transition: 'WAITING_ON_DEPT' },
      { stage: 'PLANNER', kind: 'officer.incident_transfer' }], /Addressal Officer/],
];
for (const [name, status, events, current] of cases) {
  test(`graph shows who holds the case: ${name}`, async ({ page }) => {
    const graph = await open(page, status, events);
    await expect(graph.locator('[aria-current="step"]')).toHaveCount(1);
    await expect(graph.locator('[aria-current="step"]')).toHaveText(current);
  });
}

test('replay ignores the live status', async ({ page }) => {
  const graph = await open(page, 'WAITING_ON_DEPT', [ai, route]);
  await expect(graph.locator('[aria-current="step"]')).toHaveText(/Duty Officer/);
  await page.getByLabel(/^Event/).fill('1');
  await expect(graph.locator('[aria-current="step"]')).toHaveText(/Policy checks/);
});


test('one citizen confirmation does not close a grouped incident', async ({ page }) => {
  const graph = await open(page, 'RESOLVED_PENDING_ACK', [
    { stage: 'CITIZEN', kind: 'grievance.feedback.confirm' },
  ], 'INC-2026-000300');
  await expect(graph.locator('[aria-current="step"]')).toHaveText(/Citizen/);
  await expect(graph.getByText('Waiting for citizen confirmation')).toBeVisible();
});
