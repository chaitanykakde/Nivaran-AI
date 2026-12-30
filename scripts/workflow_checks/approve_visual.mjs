// Browser approval against the disposable backend, using an explicit human test action.
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
const config=JSON.parse(readFileSync(0,'utf8'));
const require=createRequire(process.cwd()+'/apps/web/package.json');
const {chromium}=require('@playwright/test');
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||'/Applications/Chrome.app/Contents/MacOS/Google Chrome'});
try {
 const login=await fetch(config.api+'/api/officer/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:'resolver',password:config.password})});
 if(!login.ok)throw Error('Addressal test login failed');
 const session=await login.json();const page=await browser.newPage();
 await page.addInitScript(s=>sessionStorage.setItem('nivaran-officer-session',JSON.stringify(s)),session);
 await page.goto(config.admin+'/addressal/incidents/'+config.code);
 await page.getByRole('button',{name:'Approve & resolve incident',exact:true}).click();
 const dialog=page.getByRole('dialog');
 await dialog.getByLabel('Resolution note').fill(config.note);
 const pending=page.waitForResponse(r=>r.url().endsWith('/approve-resolve')&&r.request().method()==='POST');
 await dialog.getByRole('button',{name:'Approve and request citizen confirmation',exact:true}).click();
 const response=await pending;if(!response.ok())throw Error('Addressal approval returned '+response.status());
 console.log('PASS actual Addressal portal approved visual recommendation and requested citizen confirmation');
} finally {await browser.close()}
