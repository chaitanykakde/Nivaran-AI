import { test, expect } from '@playwright/test';

for (const width of [390, 1440]) {
  test(`public workflow search validates and opens a typed case at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const requested: string[] = [];
    await page.route('**/api/public/telemetry/**', route => {
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith('/recent')) return route.fulfill({ json: { cases: [] } });
      requested.push(path);
      return route.fulfill({ status: 404, json: { detail: 'Not published' } });
    });
    await page.goto((process.env.ADMIN_TEST_URL || 'http://127.0.0.1:5174') + '/public/telemetry');
    const input = page.getByLabel('Grievance or incident number', {exact:true});
    await input.fill('invalid');
    await page.getByRole('button', { name: 'Open workflow', exact: true }).click();
    await expect(page.getByRole('alert')).toContainText('Enter a complaint or incident number');
    expect(requested).toEqual([]);
    await input.fill(' #grv-2026-000076 ');
    await input.press('Enter');
    await expect(page).toHaveURL(/\/public\/telemetry\/GRV-2026-000076$/);
    await expect(page.getByRole('alert')).toContainText('unavailable for public replay');
    expect(requested).toContain('/api/public/telemetry/GRV-2026-000076');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await input.fill('INC-2026-000199');
    await page.getByRole('button', { name: 'Open workflow', exact: true }).click();
    await expect(page).toHaveURL(/\/public\/telemetry\/INC-2026-000199$/);
  });
}

test('workflow displays policy checks, department roles and required Addressal approval', async ({ page }) => {
  const id = 'GRV-2026-000076';
  await page.route('**/api/public/telemetry/**', route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/recent')) return route.fulfill({ json: { cases: [] } });
    if (path.endsWith('/stream')) return route.fulfill({ contentType: 'text/event-stream', body: 'retry: 60000\n\n' });
    return route.fulfill({ json: {
      case: { id, incident_id: null, status: 'READY_FOR_CENTRAL_APPROVAL', shielded: false, taluka: null,
        landmark: null, cluster_count: 1, sla_deadline: null, submitted_at: null, trace_url: null },
      high_water: '2', next_cursor: null,
      events: [
        { version: 1, event_id: '1', case_id: id, occurred_at: '2026-12-30T01:00:00Z', stage: 'POLICY',
          kind: 'comp3.routed', actor: 'SYSTEM', summary: 'Policy applied', verdict: 'AI_LANE' },
        { version: 1, event_id: '2', case_id: id, occurred_at: '2026-12-30T01:01:00Z', stage: 'JUDGE',
          kind: 'judge.addressal_review', actor: 'AI_SYSTEM', summary: 'Human approval required', transition: 'READY_FOR_CENTRAL_APPROVAL' },
      ].map(event => ({ transition:null, model:null, confidence:null, policy_rule:null, verdict:null, precedent_ids:[], retrieval:null, channel:null, dispatch_status:null, ...event })),
    } });
  });
  await page.goto((process.env.ADMIN_TEST_URL || 'http://127.0.0.1:5174') + '/public/telemetry/' + id);
  await page.locator('details.telemetry-architecture summary').click();
  await expect(page.locator('details.telemetry-architecture')).toContainText('Supervisor → Senior Officer');
  const graph = page.getByRole('region', { name: 'Grievance workflow' });
  await expect(graph.getByRole('button', { name: /Policy checks/ })).toBeVisible();
  await expect(graph.getByRole('button', { name: 'Duty Officer', exact: true })).toBeVisible();
  await expect(graph.getByRole('button', { name: /Addressal approval/ })).toHaveAttribute('aria-current', 'step');
  await expect(graph).toContainText('Waiting for Addressal review');
});

async function recoveringGraph(page: any, initialStatus = 200) {
  let responseStatus = initialStatus;
  const id='GRV-2026-000077';let reads=0;
  await page.addInitScript(() => {
    class Stream {
      static CLOSED=2; static instances:any[]=[]; readyState=1;
      onopen:any;onerror:any; listeners:Record<string,any>={};
      constructor(public url:string) { Stream.instances.push(this);setTimeout(()=>this.onopen?.(),0) }
      close(){this.readyState=2}
      addEventListener(name:string,handler:any){this.listeners[name]=handler}
    }
    (window as any).EventSource=Stream;
  });
  await page.route('**/api/public/telemetry/**',async(route:any)=>{
    const pathname=new URL(route.request().url()).pathname;
    if(pathname.endsWith('/recent'))return route.fulfill({json:{cases:[]}});
    reads++; const status = responseStatus;
    if(status!==200)return route.fulfill({status,json:{detail:'Temporary fixture failure'}});
    return route.fulfill({json:{case:{id,incident_id:null,status:'WAITING_ON_DEPT',shielded:false,taluka:null,landmark:null,cluster_count:null,sla_deadline:null,submitted_at:null,trace_url:null},high_water:'2',next_cursor:null,
      events:[{precedent_ids:[],version:1,event_id:'1',case_id:id,occurred_at:'2026-12-30T00:00:00Z',stage:'POLICY',kind:'comp3.routed',actor:'SYSTEM',summary:'Routed',verdict:'AI_LANE'},
        {precedent_ids:[],version:1,event_id:'2',case_id:id,occurred_at:'2026-12-30T00:01:00Z',stage:'OPERATIONS',kind:'portal.status',actor:'SYSTEM',summary:'Waiting for department',transition:'WAITING_ON_DEPT'}]}});
  });
  await page.goto((process.env.ADMIN_TEST_URL||'http://127.0.0.1:5174')+'/public/telemetry/'+id);
  return { id, reads: () => reads, recover: () => { responseStatus = 200; } };
}

test('closed stream keeps confirmed department progress and reconnects automatically',async({page})=>{
  const state=await recoveringGraph(page);
  const duty=page.getByRole('button',{name:'Duty Officer',exact:true});
  await expect(duty).toHaveAttribute('aria-current','step');
  await page.evaluate(()=>{const streams=(window as any).EventSource.instances;const s=streams[streams.length-1];s.readyState=2;s.onerror()});
  await expect(duty).toHaveAttribute('aria-current','step');
  await expect(page.getByRole('alert')).toHaveCount(0);
  await expect.poll(state.reads).toBeGreaterThan(1);
  await expect(page.getByRole('status').filter({hasText:'Live'})).toBeVisible();
});

test('searching the same unavailable number reloads its snapshot',async({page})=>{
  const state = await recoveringGraph(page, 404);
  await expect(page.getByRole('alert')).toContainText('unavailable for public replay');
  const before = state.reads(); state.recover();
  await page.getByRole('button',{name:'Open workflow',exact:true}).click();
  await expect(page.getByRole('button',{name:'Duty Officer',exact:true})).toHaveAttribute('aria-current','step');
  expect(state.reads()).toBeGreaterThan(before);
});

test('temporary snapshot failure retries without a manual page refresh',async({page})=>{
  const state = await recoveringGraph(page, 503);
  await expect(page.getByRole('alert')).toContainText('Retrying');
  const before = state.reads(); state.recover();
  await expect(page.getByRole('button',{name:'Duty Officer',exact:true})).toHaveAttribute('aria-current','step');
  expect(state.reads()).toBeGreaterThan(before);
});

test('explicit publication revocation clears the graph immediately',async({page})=>{
  await recoveringGraph(page);
  const duty=page.getByRole('button',{name:'Duty Officer',exact:true});
  await expect(duty).toHaveAttribute('aria-current','step');
  await page.evaluate(()=>{const streams=(window as any).EventSource.instances;streams[streams.length-1].listeners.revoked({data:'{}'})});
  await expect(page.getByRole('alert')).toContainText('no longer published');
  await expect(duty).not.toHaveAttribute('aria-current','step');
});
