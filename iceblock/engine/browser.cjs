/** One fresh browser per replay and a new offline context for every probe. */
'use strict';
const fs = require('node:fs');
const [playwright, exe, entry, root, specimen] = process.argv.slice(2);
const request = JSON.parse(fs.readFileSync(0, 'utf8'));
const {chromium} = require(playwright);
const adapter = require(entry);
const origin = 'https://riptide.invalid';
async function run() {
  const browser = await chromium.launch({headless:true, executablePath:exe,timeout:12000,
    args:['--disable-background-networking','--disable-component-update','--disable-sync']});
  const observations = [];
  function validate(x) {
    if (x===null || ['string','boolean'].includes(typeof x))return;
    if (typeof x==='number' && Number.isFinite(x) && (!Number.isInteger(x) || Number.isSafeInteger(x)))return;
    if (Array.isArray(x)) {for(const v of x)validate(v);return;}
    if (typeof x==='object' && Object.getPrototypeOf(x)===Object.prototype) {
      for(const v of Object.values(x))validate(v);
      return;
    }
    throw Error('Unrepresentable browser value');
  }
  const report = {run:request.run, browser:browser.version(),
    playwright:require(playwright+'/package.json').version, completed:0, closed:false};
  try {
    const html = await adapter.load(root,specimen);
    if (typeof html !== 'string' || !html.length) throw Error('empty component');
    for (const probe of request.probes) {
      const context = await browser.newContext({serviceWorkers:'block', acceptDownloads:false,
        viewport:{width:920,height:600},locale:'en-US',timezoneId:'UTC',reducedMotion:'reduce'});
      try {
        let errors = 0;
        await context.route('**/*',route=>{
          const r=route.request();
          if(r.url()===origin+'/' && r.method()==='GET' && r.isNavigationRequest())
            return route.fulfill({contentType:'text/html',body:html,
            headers:{'content-security-policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; object-src 'none'; form-action 'none'; base-uri 'none'"}});
          errors++;
          return route.abort();
        });
        const page=await context.newPage();
        page.on('pageerror',()=>{errors++;});
        page.on('crash',()=>{errors++;});
        page.on('popup',()=>{errors++;});
        page.setDefaultTimeout(3500);
        await page.goto(origin+'/');
        if(await adapter.ready(page)!==true) throw Error('missing readiness');
        const value=await adapter.observe(page,probe.input);
        if(value===undefined || errors || page.url()!==origin+'/' || context.pages().length!==1)
          throw Error('incomplete observation');
        validate(value);
        observations.push({id:probe.id,value});
        const image=await page.screenshot({animations:'disabled'});
        fs.writeFileSync('observation-'+report.completed+'.png',image,{flag:'wx'});
        if(errors)throw Error('Browser activity failed during capture');
        report.completed++;
      } finally {
        await context.close();
      }
    }
    report.healthy=true;
  } finally {
    await browser.close();
    report.closed=true;
  }
  fs.writeFileSync('browser.json',JSON.stringify(report),{flag:'wx'});
  process.stdout.write(JSON.stringify({run:request.run,observations}));
}
run().catch(err=>{console.error(err);process.exitCode=2;});
