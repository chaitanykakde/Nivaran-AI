import {createRequire} from 'node:module';
import {mkdirSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
const require=createRequire(process.cwd()+'/apps/web/package.json');
const {chromium}=require('@playwright/test');
let input='';for await(const chunk of process.stdin)input+=chunk;const cfg=JSON.parse(input);
mkdirSync(cfg.output,{recursive:true});
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||'/Applications/Chrome.app/Contents/MacOS/Google Chrome'});
const results=[];
async function snapshot(page,route,width,actor,suffix=''){
 const errors=[];const listener=e=>errors.push(e.message);page.on('pageerror',listener);
 await page.goto(cfg.admin+route);await page.locator('h1').first().waitFor();
 await page.waitForFunction(()=>![...document.querySelectorAll('[role=status]')].some(e=>/^Loading/.test(e.textContent||'')),{},{timeout:4000}).catch(()=>{});
 await page.evaluate(()=>document.fonts.ready);
 await page.waitForTimeout(120);
 const busy=page.locator('[aria-busy=true]');if(await busy.count())await busy.first().waitFor({state:'hidden',timeout:1200}).catch(()=>{});
 const geometry=await page.evaluate(()=>({overflow:document.documentElement.scrollWidth>innerWidth,
  headings:document.querySelectorAll('h1').length,primaryActions:[...document.querySelectorAll('button.btn-primary,button.desk-primary,button.release-primary')].filter(e=>!e.disabled&&e.getBoundingClientRect().width>0).map(e=>e.textContent.trim()),blank:document.body.innerText.trim().length<30,
  badControls:[...document.querySelectorAll('button,a,input,select')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0&&getComputedStyle(e).visibility!=='hidden'&&(r.right>innerWidth+1||r.left< -1)&&!e.closest('.overflow-x-auto,.release-table-wrap,.desk-table-scroll');}).slice(0,8).map(e=>e.tagName+':'+(e.getAttribute('aria-label')||e.textContent||'').trim().slice(0,60))}));
 const file=actor+'-'+width+'-'+route.replace(/\W+/g,'-')+suffix+'.png';
 await page.screenshot({path:join(cfg.output,file),fullPage:true});page.off('pageerror',listener);
 results.push({actor,width,route,file,errors,...geometry});
}
try{
 for(const width of [1440,390]){
  const anon=await browser.newPage({viewport:{width,height:1000},reducedMotion:'reduce'});
  await snapshot(anon,'/accounts',width,'anonymous');await snapshot(anon,'/public/ai-logs',width,'anonymous');await snapshot(anon,'/public/telemetry',width,'anonymous');await anon.close();
  for(const subject of cfg.subjects){
   const page=await browser.newPage({viewport:{width,height:1000},reducedMotion:'reduce'});
   await page.addInitScript(session=>sessionStorage.setItem('nivaran-officer-session',JSON.stringify(session)),subject);
   let routes;
   if(subject.role==='RESOLVING_OFFICER')routes=['/addressal/queue','/addressal/sensitive-disputes','/addressal/sla-watchlist','/addressal/joint-orders','/addressal/ai-handled','/addressal/pending-intake','/addressal/escalations','/addressal/policies','/addressal/official-notices','/addressal/incidents/'+cfg.incident];
   else if(subject.role==='SUPER_ADMIN')routes=['/dashboard','/incidents','/grievances','/grievances/'+cfg.grievance,'/cases','/activity','/escalations','/policies','/settings'];
   else routes=subject.username.startsWith('officer.')?['/resolver/work-orders','/resolver/disputes','/resolver/sla','/resolver/escalations','/resolver/official-notices','/resolver/work-orders/'+cfg.order]:['/resolver/work-orders','/resolver/escalations'];
   for(const route of routes){
    await snapshot(page,route,width,subject.username);
    if(width===390 && route===routes[0] && subject.role!=='SUPER_ADMIN'){
      const menu=page.getByRole('button',{name:'Navigation',exact:true});
      if(await menu.count()) { await menu.click();await page.screenshot({path:join(cfg.output,subject.username+'-390-navigation.png'),fullPage:true});await menu.click(); }
    }
    const modalButton = route==='/grievances/'+cfg.grievance ? page.getByRole('button',{name:'Edit case details',exact:true}) : route==='/resolver/work-orders/'+cfg.order ? page.getByRole('button',{name:'Accept & start',exact:true}) : null;
    if(modalButton && await modalButton.count()) {
      await modalButton.click();const dialog=page.getByRole('dialog');await dialog.waitFor();
      if(!await dialog.evaluate(e=>e.contains(document.activeElement)))throw Error('Dialog focus was not placed inside');
      await page.screenshot({path:join(cfg.output,subject.username+'-'+width+'-dialog.png'),fullPage:true});
      await page.keyboard.press('Escape');await dialog.waitFor({state:'hidden'});
    }
   }
   await page.close();
  }
 }
}finally{await browser.close()}
writeFileSync(join(cfg.output,'audit.json'),JSON.stringify({scope:'Synthetic local API/database; no external model/delivery',results},null,2));
console.log(JSON.stringify({screenshots:results.length,overflow:results.filter(x=>x.overflow).map(x=>({actor:x.actor,route:x.route,width:x.width})),runtimeErrors:results.filter(x=>x.errors.length),headingIssues:results.filter(x=>x.headings!==1).map(x=>({route:x.route,width:x.width,headings:x.headings}))},null,2));
if(results.some(x=>x.errors.length||x.blank||x.overflow||x.headings!==1||x.primaryActions.length>1))throw Error('A screen had a runtime error or was blank; inspect private audit report');
