// Real browser calls to the disposable API; no route interception or live models.
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
const config=JSON.parse(readFileSync(0,'utf8'));
const require=createRequire(process.cwd()+'/apps/web/package.json');
const { chromium }=require('@playwright/test');
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||'/Applications/Chrome.app/Contents/MacOS/Google Chrome'});
try {
  for(const subject of config.subjects){
    const response=await fetch(config.api+'/api/officer/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:subject.username,password:subject.password})});
    if(!response.ok)throw Error('Fixture officer login failed');
    const session=await response.json();
    const page=await browser.newPage({viewport:{width:390,height:1000}});const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.addInitScript(s=>sessionStorage.setItem('nivaran-officer-session',JSON.stringify(s)),session);
    const routes=session.role==='OFFICER'?['/resolver/work-orders','/resolver/escalations']:['/addressal/queue','/addressal/policies','/addressal/escalations'];
    for(const route of routes){
      await page.goto(config.admin+route);
      await page.locator('.desk-role').waitFor();
      const expected=session.role==='OFFICER'?{DUTY:'Duty Officer',SUPERVISOR:'Supervisor',SENIOR:'Senior Officer'}[session.department_level||'DUTY']:'Addressal Officer';
      if((await page.locator('.desk-role strong').innerText())!==expected)throw Error('Incorrect role label');
      if(/Department (Resolver )?Officer/i.test(await page.locator('body').innerText()))throw Error('Legacy role label displayed');
      if(route.endsWith('/policies')){
        await page.waitForFunction(v=>Array.from(document.querySelectorAll('.release-stats strong')).some(e=>e.textContent===v),config.version);
        if(config.version==='V2'){
          const base=process.cwd()+'/packages/catalog/tests/fixtures/policy_updates/';
          const names=['department_directory.csv','grievance_category_master.csv','local_rules.csv','fields.csv'];
          await page.getByLabel('Guideline version').selectOption('V3');
          await page.getByLabel('Four CSV files').setInputFiles(names.map(name=>({name,mimeType:'text/csv',buffer:readFileSync(base+(name==='grievance_category_master.csv'?'invalid_V3/duplicate_id.csv':'V3/'+name))})));
          await page.getByRole('button',{name:'Check files and preview',exact:true}).click();
          await page.getByRole('alert').waitFor();
          if(!(await page.locator('.release-stats').innerText()).includes('V2'))throw Error('Invalid browser upload changed active version');
          await page.getByLabel('Four CSV files').setInputFiles(names.map(name=>base+'V3/'+name));
          await page.getByRole('button',{name:'Check files and preview',exact:true}).click();
          await page.getByRole('heading',{name:'2. Review the changes',exact:true}).waitFor();
          if(!(await page.locator('.release-stats').innerText()).includes('V2'))throw Error('Preview activated policy without Apply');
          console.log('PASS actual browser rejected invalid V3 and previewed valid V3 while keeping V2 active');
        }
      }
      if(route.endsWith('/escalations')||route.endsWith('/policies'))await page.waitForFunction(()=>document.querySelector('.release-page')?.getAttribute('aria-busy')==='false');
      if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('Mobile overflow '+route);
      if(errors.length)throw Error(errors.join(';'));
    }
    console.log('PASS real portal '+subject.username+' under '+config.version);await page.close();
  }
  const page=await browser.newPage({viewport:{width:390,height:1000}});await page.goto(config.citizen);
  await page.locator('body').waitFor();
  const result=await page.evaluate(async()=>{const r=await fetch('/api/reference/categories');return {status:r.status,data:await r.json()}});
  if(result.status!==200||result.data.categories.length!==config.categories)throw Error('Citizen catalog does not match active policy');
  console.log('PASS real citizen portal catalog '+config.version+' '+config.categories+' categories');await page.close();
} finally {await browser.close();}
