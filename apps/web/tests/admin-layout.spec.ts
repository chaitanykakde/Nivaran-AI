import {test,expect} from '@playwright/test';
const base=process.env.ADMIN_TEST_URL||'http://127.0.0.1:5174';
async function fixture(page:any,role='RESOLVING_OFFICER'){
 await page.addInitScript((role:string)=>sessionStorage.setItem('nivaran-officer-session',JSON.stringify({token:'synthetic-layout-session',username:role==='OFFICER'?'officer.d002':'resolver',role,department_level:'DUTY',department_id:role==='OFFICER'?'D002':null,taluka_scope:null})),role);
 await page.route('**/api/**',async(route:any)=>{
  const path=new URL(route.request().url()).pathname;
  if(path.includes('/reference/'))return route.fulfill({json:{categories:[],departments:[],talukas:[],taluka_ids:[]}});
  if(path.endsWith('/policies/active'))return route.fulfill({json:{version:'V4',application_status:'COMPLETE'}});
  if(path.endsWith('/policies/history'))return route.fulfill({json:{imports:[]}});
  if(path.endsWith('/official-notices'))return route.fulfill({json:{notices:[],runs:[],sources:[]}});
  if(path.endsWith('/sla-notifications'))return route.fulfill({json:{reminders:[]}});
  if(path.endsWith('/notifications'))return route.fulfill({json:{notifications:[]}});
  if(path.endsWith('/delivery-status')||path.endsWith('/sla-delivery-status'))return route.fulfill({json:{deliveries:[]}});
  return route.fulfill({json:{incidents:[],orders:[],grievances:[]}});
 });
}
for(const width of [1440,390]){
 test(`officer navigation is grouped, accessible and does not hide page content at ${width}`,async({page})=>{
  await page.setViewportSize({width,height:900});await fixture(page);
  await page.goto(base+'/addressal/queue');
  await expect(page.getByRole('heading',{name:'Human action queue',exact:true})).toBeVisible();
  if(width===390){
   await expect(page.getByRole('navigation',{name:'Addressal navigation'})).toBeHidden();
   const heading=await page.getByRole('heading',{name:'Human action queue',exact:true}).boundingBox();expect(heading!.y).toBeLessThan(190);
   await page.getByRole('button',{name:'Navigation',exact:true}).click();
  }
  const nav=page.getByRole('navigation',{name:'Addressal navigation'});
  await expect(nav).toContainText('Work');await expect(nav).toContainText('Manage');
  for(const label of ['Policy updates','Official notices','Follow-up and deadlines']){
   const link=nav.getByRole('link',{name:label,exact:true});await expect(link).toBeVisible();await expect(link.locator('svg')).toHaveCount(1);
  }
  await nav.getByRole('link',{name:'Policy updates',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Policy updates',exact:true})).toBeVisible();
  if(width===390)await expect(nav).toBeHidden();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 });
 test(`department notice publish control remains reachable at ${width}`,async({page})=>{
  await page.setViewportSize({width,height:900});await fixture(page,'OFFICER');
  await page.goto(base+'/resolver/official-notices');
  const publish=page.getByRole('button',{name:'Publish notice',exact:true});await publish.scrollIntoViewIfNeeded();await expect(publish).toBeInViewport();
  expect(await publish.evaluate((e:HTMLElement)=>{let p=e.parentElement;while(p&&!p.matches('main')){if(getComputedStyle(p).overflowY==='hidden'&&p.scrollHeight>p.clientHeight)return false;p=p.parentElement}return true})).toBe(true);
  await expect(page.locator('form.desk-dialog')).toHaveCSS('max-height','none');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 });
}
test('policy loading and retry never claim original guidelines or empty success',async({page})=>{
 await fixture(page);let fail=true;let release:()=>void=()=>{};const held=new Promise<void>(r=>release=r);
 await page.route('**/api/officer/policies/active',async route=>{await held;return fail?route.fulfill({status:503,json:{detail:'Guidelines unavailable'}}):route.fulfill({json:{version:'V4',application_status:'COMPLETE'}})});
 await page.goto(base+'/addressal/policies');
 await expect(page.getByRole('status')).toContainText('Loading current guidelines');
 await expect(page.locator('.release-stats')).toHaveCount(0);
 release();await expect(page.getByRole('alert')).toContainText('Guidelines unavailable');
 fail=false;await page.getByRole('button',{name:'Retry',exact:true}).click();
 await expect(page.locator('.release-stats')).toContainText('V4');await expect(page.getByRole('alert')).toHaveCount(0);
});
test('empty department queue retains filters and a clean actionable page',async({page})=>{
 await fixture(page,'OFFICER');await page.goto(base+'/resolver/work-orders');
 await expect(page.getByText('No work orders in this view.',{exact:true})).toBeVisible();
 await expect(page.getByRole('heading',{level:1})).toHaveCount(1);
 await expect(page.locator('button.desk-primary:enabled')).toHaveCount(0);
});

test('disabled notice deployment does not present working publish controls',async({page})=>{
 await fixture(page,'OFFICER');
 await page.route('**/api/officer/official-notices',route=>route.fulfill({status:404,json:{detail:'Official notices are disabled'}}));
 await page.goto(base+'/resolver/official-notices');
 await expect(page.getByRole('heading',{name:'Notices are not enabled',exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Publish notice',exact:true})).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Check again',exact:true})).toBeVisible();
});
