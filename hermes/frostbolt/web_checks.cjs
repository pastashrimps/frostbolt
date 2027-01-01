"use strict";
// One fresh, ephemeral context per example. No project files on disk, server,
// profile, credentials or external navigations are supplied to the browser.
const fs = require("node:fs");
const { chromium } = require(process.argv[2]);
const data = JSON.parse(fs.readFileSync(0,"utf8"));
const origin = "https://fixture.frostbolt.invalid";
const csp = [
  "sandbox allow-scripts allow-same-origin allow-forms", "default-src 'none'", "base-uri 'none'",
  "object-src 'none'", "frame-src 'none'", "form-action 'none'", "worker-src 'none'",
  "connect-src 'none'", "script-src 'self' 'unsafe-inline'", "style-src 'self' 'unsafe-inline'",
  "img-src data:", "font-src data:", "media-src 'none'"
].join("; ");
const shortText = value => String(value).normalize("NFC").trim().replace(/\s+/g," ").slice(0,4096);
const allowed = new Set(["document","script","stylesheet"]);
function control(bad) {
  return {file:"control.html",steps:[["fill","#v","Quartz"],["click","#save"]],check:["text","#answer"],
    assets:{"control.html":'<!DOCTYPE html><title>Control</title><body><input id=v><button id=save>Record</button><p id=answer>Empty</p><script>document.querySelector("#save").onclick = () => document.querySelector("#answer").textContent = '+
         (bad?'"Wrong"':'document.querySelector("#v").value')+';</script></body>'}};
}
function find(page,target) {
  if(typeof target !=="string" || !target.length || target.length>140 || target.includes(">>"))throw Error("selector");
  return target.startsWith("@") ? page.getByRole("button",{name:target.slice(1),exact:true}) : page.locator("css="+target);
}
async function orderedRows(page,selector){
  const nodes=find(page,selector);
  if(await nodes.count()>24)throw Error("too many rows");
  const rows=await nodes.evaluateAll(items=>items.map(e=>{
    // Keep the browser boundary small. Do not clip text to a shared prefix.
    const t=e.innerText;
    return e.childElementCount===0&&typeof t==="string"&&t.length<=256?t:null;
  }));
  for(let i=0;i<rows.length;i++){
    if(rows[i]===null||!(await nodes.nth(i).isVisible()))throw Error("unreadable row");
  }
  return rows;
}
async function exercise(browser,trial) {
  const ctx=await browser.newContext({
    offline:true,acceptDownloads:false,serviceWorkers:"block",javaScriptEnabled:true,
    viewport:{width:1120,height:780},locale:"en-US",timezoneId:"UTC",permissions:[],
    reducedMotion:"reduce",ignoreHTTPSErrors:false
  });
  const loaded=new Set();
  let blocked=false,failed=false,where="opening the page",expectedUrl;
  try {
    const assets=trial.assets||Object.fromEntries((trial.paths||[]).filter(p=>Object.hasOwn(data.files,p)).map(p=>[p,data.files[p]]));
    expectedUrl = origin+"/"+trial.file.split("/").map(encodeURIComponent).join("/");
    ctx.setDefaultTimeout(1100);ctx.setDefaultNavigationTimeout(2800);
    await ctx.addInitScript(()=>{
      for(const k of ["RTCPeerConnection","webkitRTCPeerConnection","WebTransport","WebSocket","Worker","SharedWorker","open","showOpenFilePicker","showSaveFilePicker"]) {
        try {Object.defineProperty(globalThis,k,{value:undefined,configurable:false})}catch{}
      }
    });
    await ctx.route("**/*", async route=>{
      try {
        const request=route.request(), url=new URL(request.url()), type=request.resourceType();
        const path=decodeURIComponent(url.pathname.slice(1));
        if(request.method()!=="GET" || url.origin!==origin || !allowed.has(type) ||
           !Object.hasOwn(assets,path) || (type==="document" && (path!==trial.file || request.url()!==expectedUrl)) ||
           (type==="script" && !/\.(m?js|cjs)$/i.test(path)) ||
           (type==="stylesheet" && !/\.css$/i.test(path))) {
          blocked=true;return await route.abort();
        }
        await route.fulfill({status:200,body:assets[path],headers:{
          "content-type":({"document":"text/html","script":"text/javascript","stylesheet":"text/css"})[type]+"; charset=utf-8",
          "content-security-policy":csp, "x-content-type-options":"nosniff", "cache-control":"no-store",
          "permissions-policy":"camera=(), microphone=(), geolocation=(), payment=(), usb=(), bluetooth=()"}});
        loaded.add(path);
      }catch{blocked=true;await route.abort().catch(()=>{})}
    });
    const page=await ctx.newPage();
    // Observe the browser's script classification before any page code can
    // change a script tag. Restrict this session to the ephemeral offline page.
    const kinds=new Set();
    if(trial.check?.[0]==="classic"){
      const session=await ctx.newCDPSession(page);
      session.on("Debugger.scriptParsed",e=>{
        if(e.hasSourceURL||!e.url||!e.url.startsWith(origin+"/"))return;
        try{
          const url=new URL(e.url);
          if(url.origin===origin&&decodeURIComponent(url.pathname.slice(1))===trial.check[1]){
            kinds.add(e.isModule===true?"module":e.isModule===false?"classic":"unknown");
          }
        }catch{}
      });
      await session.send("Debugger.enable");
      await session.send("Debugger.setSkipAllPauses",{skip:true});
    }
    ctx.on("page",p=>{blocked=true;p.close().catch(()=>{})});
    page.on("pageerror",()=>{failed=true});
    page.on("download",d=>{blocked=true;d.cancel().catch(()=>{})});
    page.on("dialog",d=>{blocked=true;d.dismiss().catch(()=>{})});
    page.on("console",m=>{if(m.type()==="error"&&/content security policy|violates the following/i.test(m.text()))blocked=true});
    const nav=await page.goto(expectedUrl,{waitUntil:"load"});
    if(!nav || nav.status()!==200)throw Error("load");
    let i=0,visibleBeforeReload=false,priorRows=null;
    for (const [action,selector,value] of trial.steps) {
      where="action "+(++i)+" ("+action+")";
      if(action==="reload"){
        if(page.url()!==expectedUrl)throw Error("different page");
        // A selector never seen is a gap. A previously visible required
        // value that disappears on a clean reload is an observed regression.
        // State assertions also require an actual control. Count and
        // visibility queries allow absence and keep their ordinary values.
        if(i===trial.steps.length&&["text","rawText","value","contains","checked","disabled"].includes(trial.check[0])){
          const before=find(page,trial.check[1]);
          visibleBeforeReload=await before.count()===1 && await before.isVisible();
          if(visibleBeforeReload&&trial.check[0]==="checked")await before.isChecked();
          if(visibleBeforeReload&&trial.check[0]==="disabled"){
            visibleBeforeReload=await before.evaluate(e=>e.matches("button,input,select,textarea,fieldset,option,optgroup,[role=button],[aria-disabled]"));
          }
        }
        if(i===trial.steps.length&&trial.check[0]==="restoredOrder"){
          await page.waitForTimeout(95);
          priorRows=await orderedRows(page,trial.check[1]);
        }
        const next=await page.reload({waitUntil:"load"});
        if(!next||next.status()!==200||page.url()!==expectedUrl)throw Error("reload");
        continue;
      }
      if(action==="viewport"){
        if(!Number.isInteger(selector)||!Number.isInteger(value)||selector<280||selector>1920||value<320||value>1440)throw Error("viewport");
        await page.setViewportSize({width:selector,height:value});
        continue;
      }
      const el=find(page,selector);
      if(action==="tryClick"){
        // A reviewed negative path may intentionally exercise a disabled
        // native control. Send a real pointer click after hit-testing the
        // visible control. Never remove disabled or dispatch a synthetic event.
        if(await el.evaluate(e=>e.matches(":disabled"))){
          await el.scrollIntoViewIfNeeded();
          const point=await el.evaluate(e=>{
            const r=e.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
            const hit=document.elementFromPoint(x,y);
            return e.matches(":disabled") && r.width>0 && r.height>0 && hit && e.contains(hit) ? [x,y] : null;
          });
          if(!point)throw Error("disabled target obscured");
          await page.mouse.click(...point);
        }else await el.click();
      }
      else if(action==="click")await el.click();
      else if(action==="fill")await el.fill(value);
      else if(action==="select")await el.selectOption({value});
      else if(action==="press" && ["Enter","Tab","Space","Escape"].includes(value))await el.press(value);
      else throw Error("unsupported action");
    }
    const [how,sel]=trial.check;
    where="the "+how+" observation";
    const target=["loaded","classic"].includes(how)?null:find(page,sel);
    // Allow the UI one brief interval to render. Never poll for the desired answer.
    await page.waitForTimeout(95);
    let value;
    if(visibleBeforeReload && !(await target.isVisible())){
      await page.waitForTimeout(360);
      if(!blocked&&!failed&&page.url()===expectedUrl&&!(await target.isVisible()))
        return {defect:"The required visible value disappeared after reloading the page.",loaded:[...loaded].sort()};
    }
    if(how==="loaded")value=loaded.has(sel);
    else if(how==="restoredOrder"){
      if(!priorRows||priorRows.length<3||priorRows.every((s,i)=>s===priorRows[priorRows.length-1-i])){
        return {gap:"The list needs at least three visible rows whose values distinguish forward from reverse order."};
      }
      const after=await orderedRows(page,sel);
      value=priorRows.length===after.length&&priorRows.every((s,i)=>s===after[i]);
    }
    else if(how==="classic"){
      if(loaded.has(sel)&&(kinds.size!==1||kinds.has("unknown")))return {gap:"Could not establish one script type for the named file."};
      value=loaded.has(sel)&&kinds.has("classic");
    }
    else if(how==="labeled"){
      const fields=target.and(page.locator("input:not([type=hidden]),textarea,select"));
      value=(await target.count())===1&&(await fields.count())===1&&await fields.isVisible()
           &&(await fields.and(page.getByLabel(/\S/)).count())===1;
    }
    else if(how==="rowTexts")value=(await orderedRows(page,sel)).map(t=>t.trim());
    else if(how==="populated")value=(await target.filter({visible:true}).count())>0;
    else if(how==="count")value=await target.count();
    else if(how==="visible")value=await target.isVisible();
    else if(how==="value")value=await target.inputValue();
    else if(how==="checked")value=await target.isChecked();
    else if(how==="disabled"||how==="focused"||how==="fits"){
      if(!await target.isVisible())return {gap:"The selected control or region is not visible."};
      if(how==="disabled")value=await target.isDisabled();
      else if(how==="focused")value=await target.evaluate(e=>e===document.activeElement);
      else value=await target.evaluate(e=>{
        const r=e.getBoundingClientRect(),w=document.documentElement.clientWidth;
        return r.left>=-1 && r.right<=w+1 && r.width>0 && e.scrollWidth<=w+1 && document.documentElement.scrollWidth<=w+1;
      });
    }
    else if(how==="rawText"){
      if(!await target.isVisible())return {gap:"The selected value was not visible."};
      if(await target.locator("css=:scope > *").count())return {gap:"Select a visible leaf element for an exact text check."};
      value=await target.textContent();
      if(typeof value!=="string")return {gap:"Exact text was unavailable."};
    }else if(how==="text"||how==="contains"){
      if(!await target.isVisible())return {gap:"The selected text was not visible."};
      const raw=await target.innerText();
      if(raw.length>4096)return {gap:"This observation needs a narrower selector."};
      value=shortText(raw);
    }else throw Error("unknown observation");
    if(blocked || page.url().split("#")[0]!==expectedUrl)return {gap:"A resource, permission or navigation fell outside the offline page."};
    if(failed)return {gap:"The page reported a script error. Check its runtime and dependencies."};
    if(typeof value==="string"&&value.length>4096)return {gap:"The returned value was too large."};
    return trial.assets ? {value} : {value,loaded:[...loaded].sort()};
  }catch{
    return {gap:"Could not complete "+where+". Check the selected controls and offline dependencies."};
  }finally{await ctx.close().catch(()=>{})}
}
async function main(){
  let browser;
  try{
    browser=await chromium.launch({executablePath:process.argv[3],headless:true,chromiumSandbox:true,timeout:9000,
      args:["--disable-background-networking","--disable-component-update","--disable-domain-reliability","--disable-sync",
        "--no-first-run","--disable-extensions","--disable-default-apps","--no-pings","--disable-breakpad",
        "--host-resolver-rules=MAP * ~NOTFOUND","--force-webrtc-ip-handling-policy=disable_non_proxied_udp"]});
    const out=[];
    if(data.tests.some(t=>t.check?.[0]==="loaded")){
      for(const want of [true,false]){
        const content="<!doctype html><title>Control</title><body>"+(want?'<script src="check.js"></script>':'');
        const checked=await exercise(browser,{file:"check.html",steps:[],check:["loaded","check.js"],
          assets:{"check.html":content,"check.js":"void 0;"}});
        if(checked.value!==want)throw Error("asset control");
      }
    }
    if(data.tests.some(t=>t.check?.[0]==="rowTexts")){
      for(const values of [["7","2","8"],["7 2 8"],["7 2","8",""],["2","7","8"]]){
        const list="<ul>"+values.map(v=>"<li>"+(v||"&nbsp;")+"</li>").join("")+"</ul>";
        const checked=await exercise(browser,{file:"check.html",steps:[],check:["rowTexts","ul li"],
          assets:{"check.html":"<!doctype html><title>Control</title><body>"+list}});
        if(JSON.stringify(checked.value)!==JSON.stringify(values))throw Error("row text control");
      }
    }
    if(data.tests.some(t=>t.check?.[0]==="populated")){
      for(const want of [true,false]){
        const list="<ul><li"+(want?"":" hidden")+">One</li></ul>";
        const checked=await exercise(browser,{file:"check.html",steps:[],check:["populated","ul li"],
          assets:{"check.html":"<!doctype html><title>Control</title><body>"+list}});
        if(checked.value!==want)throw Error("list presence control");
      }
    }
    if(data.tests.some(t=>t.check?.[0]==="restoredOrder")){
      for(const want of [true,false]){
        const initial='<ol><li>3</li><li>1</li><li>8</li></ol>';
        const js="if(sessionStorage.getItem('seen')&&"+(!want)+"){document.querySelector('ol').innerHTML='<li>8</li><li>1</li><li>3</li>'}sessionStorage.setItem('seen','1')";
        const checked=await exercise(browser,{file:"check.html",steps:[["reload"]],check:["restoredOrder","ol li"],
          assets:{"check.html":"<!doctype html><title>Control</title><body>"+initial+"<script>"+js+"</script>"}});
        if(checked.value!==want)throw Error("reload order control");
      }
    }
    for(const how of ["classic","labeled"]){
      if(!data.tests.some(t=>t.check?.[0]===how))continue;
      for(const want of [true,false]){
        const fragment=how==="classic"
          ?'<script '+(want?'':'type="module" ')+'src="check.js"></script>'
          :(want?'<label for="f">Count</label>':'')+'<input id="f" placeholder="Count">';
        const checked=await exercise(browser,{file:"check.html",steps:[],check:[how,how==="classic"?"check.js":"#f"],
          assets:{"check.html":"<!doctype html><title>Control</title><body>"+fragment,"check.js":"void 0;"}});
        if(checked.value!==want)throw Error(how+" control");
      }
    }
    for(const test of data.tests) {
      const row = await exercise(browser,test.control? control(test.control==="bad") : test);
      out.push({id:test.id,...row});
    }
    return out;
  }finally{if(browser)await browser.close()}
}
main().then(rows=>process.stdout.write(JSON.stringify(rows))).catch(()=>{process.exitCode=2});
