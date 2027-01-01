"""Render the local illustrated handbook. The built HTML has no network dependency."""
from pathlib import Path
from markdown_it import MarkdownIt
from html import escape
import re
root=Path(__file__).resolve().parents[1]
source=(root/"GUIDE.md").read_text()
render=MarkdownIt("commonmark",{"html":False,"linkify":False}).enable("table").render
lead,*topics=source.split("\n## ")
links=[];items=[]
for i,topic in enumerate(topics,1):
    title,content=topic.split("\n",1)
    name=re.sub(r"[^a-z0-9]+","-",title.lower())
    links.append(f'<a href="#{name}"><span>{i:02}</span> {escape(title)}</a>')
    article=render(content)
    article=re.sub(r'<p><img src="([^"]+)" alt="([^"]+)"\s*/?></p>',
        r'<figure><a href="\1" target="_blank" rel="noopener"><img src="\1" alt="\2"></a></figure>',article)
    article=article.replace('<table>','<div class="table"><table>').replace('</table>','</table></div>')
    if title=="What Iceblock can check":
        start=article.index('<div class="table">',article.index("Follow a repair"))
        end=article.index('</table></div>',start)+len('</table></div>')
        article=article[:start]+'<div id="repair-results">'+article[start:end]+'</div>'+article[end:]
    if title=="Read the evidence":
        start=article.index('<div class="table">')
        end=article.index('</table></div>',start)+len('</table></div>')
        article=article[:start]+'<div id="example-results">'+article[start:end]+'</div>'+article[end:]
    if i==1:
        cut=article.index('<pre>')
        end=article.index('</pre>')+6
        article=article[cut:end]+article[:cut]+article[end:]
    items.append(f'<section id="{name}"><h2><small>{i:02}</small>{escape(title)}</h2>{article}</section>')
head="""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file: data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'">
<title>Frostbolt for Hermes · A first project</title>
<style>
*{box-sizing:border-box}html{color:#354966;background:#fff;font:16px/1.63 ui-sans-serif,-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;letter-spacing:-.008em}
body{margin:0}b,strong,h1,h2{color:#142641}strong{font-weight:625}a{color:#134fba;text-underline-offset:3px}a:focus-visible,button:focus-visible{outline:3px solid #609bfc;outline-offset:2px}
main{max-width:1220px;margin:auto;display:grid;grid-template-columns:243px minmax(0,1fr);gap:clamp(36px,6.2vw,92px);padding:0 36px}
aside{padding:52px 0 28px;position:sticky;align-self:start;top:0;max-height:100vh;overflow:auto}
.logo{display:flex;align-items:center;gap:9px;font-weight:700;font-size:21px;letter-spacing:-.04em;color:#132847;text-decoration:none}
.logo svg{color:#245fd9}aside>small,header>small,footer{color:#546c90;font:11px/1.6 ui-monospace,monospace;letter-spacing:.04em;text-transform:uppercase}
aside>small{display:block;padding:6px 0 25px 2px}nav{border-top:1px solid #dbe3ec;padding:18px 0}nav a{display:grid;grid-template-columns:25px auto;margin:3px 0;line-height:1.45;align-items:baseline;text-decoration:none;padding:10px;font-size:13.5px;color:#425475;border-radius:9px;font-weight:550}
nav a span{font:11px ui-monospace,monospace;color:#6a809e}nav a:hover,nav a.active{color:#1555bb;background:#eaf2ff}nav a.active span{color:inherit}
article{min-width:0;padding-top:57px;max-width:880px}header>small{color:#165abc;font-weight:650}
h1{font-size:clamp(36px,4.2vw,60px);font-weight:675;letter-spacing:-.057em;line-height:1.08;margin:14px 0 24px}
h2{display:flex;align-items:baseline;gap:12px;letter-spacing:-.04em;font-size:clamp(24px,2.6vw,34px);margin:0 0 23px;line-height:1.15;font-weight:640}
h2 small{font:600 15px/1 ui-monospace,monospace;color:#2862c9;letter-spacing:0}header p:first-of-type{font-size:19px;line-height:1.52;max-width:730px}header p:last-child,em{font-size:14px;color:#546785}
section{border-top:1px solid #dbe5f1;padding:42px 0 30px;scroll-margin-top:8px;overflow-wrap:anywhere}
p{margin:0 0 18px}header{padding-bottom:18px}ol,ul{padding-left:1.5em}li{padding:1px 0 10px 7px}li::marker{color:#245abd;font-weight:650}
figure{padding:0;display:flex;justify-content:center;margin:24px 0 18px}img{display:block;max-width:100%;height:auto;border:1px solid #d9e4f1;border-radius:13px;box-shadow:0 9px 30px #132e5010}
.table{border:1px solid #d9e2ee;border-radius:11px;overflow:auto;margin:22px 0}
table{border-collapse:collapse;width:100%;text-align:left;font-size:14px;line-height:1.55}td,th{overflow-wrap:anywhere;border-bottom:1px solid #dfe6ef;vertical-align:top;padding:13px 15px}th{font-size:13px;color:#334a6a;background:#f2f6fb}
td:first-child{font-weight:580;color:#132d52;min-width:115px;width:24%}tr:last-child td{border:0}td code{font-size:.93em}
code,pre,button{font:13px/1.6 ui-monospace,SFMono-Regular,monospace}code{padding:2px 4px;border-radius:4px;background:#ecf2fc;color:#21519a}
pre{position:relative;margin:20px 0 22px;padding:49px 22px 18px;border-radius:13px;background:#142643;color:#d9ecff;white-space:pre-wrap;overflow-wrap:anywhere;letter-spacing:-.01em}
pre:before{content:'Hermes chat';position:absolute;left:22px;top:15px;color:#abc9ff;font:600 12px/1.5 -apple-system,BlinkMacSystemFont,sans-serif}
pre:has(.language-sh):before{content:'Terminal · Optional'}pre code{color:inherit;background:none;padding:0;font-size:14px}
button{position:absolute;right:12px;top:10px;padding:4px 11px;border:1px solid #7194c4;background:#274573;color:white;border-radius:7px;cursor:pointer;font:550 12px/1.55 -apple-system,BlinkMacSystemFont,sans-serif}
button:hover{background:#335b95}footer{border-top:1px solid #dbe5f1;padding:23px 0 55px;display:flex;justify-content:space-between}
.example{border-radius:14px;background:#f7faff;border:1px solid #ccdaee;padding:18px 22px;margin:20px 0}
.example h4{font-size:13px;color:#45638c;letter-spacing:.01em;font-weight:590;margin:0}
.example .art{display:grid;grid-template-columns:1fr auto;gap:10px;align-items:center;margin-bottom:14px}
.example .art span{font:12px ui-monospace,monospace;color:#4b6991}
.example fieldset{border:none;margin:0;padding:0;display:flex;gap:4px;flex-wrap:wrap}
.example label{position:relative;flex:1 1 110px;cursor:pointer}
.example input{position:absolute;opacity:0;margin:0}
.example label span{background:white;border:1px solid #c3d3e8;color:#32537b;display:block;text-align:center;font-size:13px;line-height:1.4;font-weight:600;padding:9px 5px;border-radius:8px}
.example input:checked+span{background:#1a52ae;border-color:#1a52ae;color:white}
.example input:focus-visible+span{outline:3px solid #6398e9;outline-offset:1px}
.example .result{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:18px 0 10px}
.example .result div{padding-left:11px;border-left:3px solid #189268}
.example.warn .result div{border-color:#cb731d}
.example em{display:block;color:#546985;font-size:12px;font-style:normal;font-weight:550}
.example .result b{display:block;color:#126447;font-size:16px;letter-spacing:.005em}
.example.warn .result b{color:#8a450c}
.example p{margin:14px 0 0;color:#284165;font-size:15px}
.example small{display:block;font-size:13px;color:#526988;margin-top:10px}
@media(max-width:540px){.example{padding:14px}.example .result,.example .art{grid-template-columns:1fr}.example label{flex-basis:100%}}
#repair-results .result{margin-bottom:15px}
#repair-results .scores{table-layout:fixed;border:1px solid #d6e0ed;background:white;margin:0}
#repair-results .scores :is(th,td){width:auto;min-width:0;text-align:center;font-size:14px;padding:8px 5px}
#repair-results .scores td{font-variant-numeric:tabular-nums;color:#253b59}
#repair-results .scores .good{color:#116442;font-weight:600}
#repair-results .scores .bad{background:#fff0d9;color:#8a450c;font-weight:650}
@media(max-width:480px){#repair-results .scores :is(th,td){font-size:12px;padding:7px 2px}}
@media screen{#example-results.ready>.table,#repair-results.ready>.table{display:none}}
@media print{.example{display:none}}
@media(max-width:900px){main{display:block;padding:0 24px}aside{position:static;padding-top:23px;max-height:none}aside>small{padding-bottom:14px}nav{display:grid;grid-template-columns:1fr 1fr;padding:9px 0;border-bottom:1px solid #dbe3ec}nav a{font-size:13px;padding:6px}article{padding-top:4px}section{padding-top:29px}}
@media(max-width:540px){main{padding:0 16px}nav{grid-template-columns:auto}nav a{margin:0;padding:4px}td,th{padding:8px;font-size:13px}td:first-child{min-width:78px}pre{padding-inline:16px}h1{font-size:38px}aside{padding-bottom:16px}body{font-size:15px}}
@media print{aside,button,footer{display:none}main{display:block;padding:0}article{padding-top:0}pre{color:#123;background:white;border:1px solid #ccc}img{max-height:50vh}h2{break-after:avoid}tr,figure,pre{break-inside:avoid}}
figure:has(img[src*="steer"]){max-width:370px;margin-inline:auto}
</style></head><body><main><aside><a class="logo" href="#top"><svg width="30" height="30" viewBox="0 0 32 32" fill="none" aria-hidden="true"><path d="M13 29 3 23V9L16 1l5 3m-1 24 9-5V9l-4-2" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/><path d="M20 2 7 18h8l-3 13 14-18h-8z" fill="currentColor"/></svg>Frostbolt</a><small>Hermes plugin · 1.6.8</small><nav aria-label="Guide sections">"""
foot="""<footer><span>Hermes 1.6.8 · Frostbolt 0.6.0</span><a href="#top">Back to top</a></footer></article></main>
<script>
const repair=document.getElementById('repair-results');
if(repair){
  const rows=Array.from(repair.querySelectorAll('tbody tr'),tr=>Array.from(tr.cells,c=>c.textContent.trim()));
  const stages=Array.from(repair.querySelectorAll('th'),c=>c.textContent.trim()).slice(2);
  const notes=[
    'A negative score came back unchanged on both runs. One repair worker receives that failure and the original expectations.',
    'The private draft now meets all four expectations. Frostbolt keeps the first result and checks the saved candidate again.',
    'Independent QA repeated the four checks. You still decide whether the remaining gaps are acceptable.'
  ];
  const demo=document.createElement('div');demo.className='example';
  demo.innerHTML=`<div class="art"><h4>Clamp a score to 0–100</h4><span>Simulated example</span></div>
    <fieldset aria-label="Choose a repair stage"></fieldset>
    <div aria-live="polite" aria-atomic="true"><div class="result">
    <div><em>Frozen examples</em><b></b></div><div><em>Next step</em><b></b></div></div>
    <table class="scores"><thead><tr><th scope="col">Input</th><th scope="col">Expected</th><th scope="col">Observed</th><th scope="col">Result</th></tr></thead><tbody></tbody></table>
    <p></p></div><small>Choose a stage to compare results. This example does not start a worker.</small>`;
  function showStage(i){
    const body=demo.querySelector('tbody');body.replaceChildren();
    let passed=0;
    for(const source of rows){
      const ok=source[1]===source[i+2];if(ok)passed++;
      const row=body.insertRow();
      for(const value of [source[0],source[1],source[i+2],ok?'Pass':'Fail'])row.insertCell().textContent=value;
      row.lastElementChild.className=ok?'good':'bad';
    }
    demo.classList.toggle('warn',passed<rows.length);
    const fields=demo.querySelectorAll('.result b');
    fields[0].textContent=passed+' of '+rows.length+' passed';
    fields[1].textContent=['Repair draft','Check saved files','Your decision'][i];
    demo.querySelector('p').textContent=notes[i];
  }
  stages.forEach((name,i)=>{
    const label=document.createElement('label'),choice=document.createElement('input'),caption=document.createElement('span');
    choice.type='radio';choice.name='repair-stage';choice.checked=i===0;choice.onchange=()=>showStage(i);
    caption.textContent=name;label.append(choice,caption);demo.querySelector('fieldset').append(label);
  });
  if(stages.length===3&&rows.length===4){showStage(0);repair.append(demo);repair.classList.add('ready')}
}
const records=document.getElementById('example-results');
if(records){
  const rows=Array.from(records.querySelectorAll('tbody tr'),tr=>Array.from(tr.cells,cell=>cell.textContent.trim()));
  const lesson=document.createElement('div');lesson.className='example';
  lesson.innerHTML=`<div class="art"><h4>Eight files · Reviewed test enabled</h4><span>Example only</span></div>
    <fieldset aria-label="Select an example stage"></fieldset>
    <div aria-live="polite" aria-atomic="true"><div class="result">
    <div><em>Source checks</em><b></b></div><div><em>Python suite</em><b></b></div>
    </div><p></p></div><small>Switch stages to read the recorded result. No tests run from this page.</small>`;
  const pick=i=>{
    const row=rows[i];
    lesson.classList.toggle('warn',i===0);
    lesson.querySelectorAll('b').forEach((field,index)=>field.textContent=row[1+index]);
    lesson.querySelector('p').textContent=row[3];
  };
  rows.forEach(([title],i)=>{
    const label=document.createElement('label'),input=document.createElement('input'),caption=document.createElement('span');
    input.type='radio';input.name='practice-stage';input.value=String(i);input.checked=i===0;input.onchange=()=>pick(i);caption.textContent=title;
    label.append(input,caption);lesson.querySelector('fieldset').append(label)
  });
  if(rows.length===3){pick(0);records.append(lesson);records.classList.add('ready')}
}
const tabs=[...document.querySelectorAll("nav a")],sections=[...document.querySelectorAll("section")];
function current(){let index=0;sections.forEach((s,i)=>{if(s.getBoundingClientRect().top<145)index=i});tabs.forEach((a,i)=>a.classList.toggle("active",i===index))}
current();addEventListener("scroll",current,{passive:true});
document.querySelectorAll("pre code").forEach(code=>{const b=document.createElement('button');b.textContent='Copy';b.onclick=async()=>{
try{await navigator.clipboard.writeText(code.textContent.trim());b.textContent='Copied'}
catch{const r=document.createRange();r.selectNodeContents(code);const s=getSelection();s.removeAllRanges();s.addRange(r);b.textContent='Press ⌘C'}
setTimeout(()=>b.textContent='Copy',2000)};code.after(b)})
</script></body></html>"""
(root/"Start Here.html").write_text(head+''.join(links)+'</nav></aside><article id="top"><header><small>Getting started · One local chat</small>'+render(lead)+'</header>'+''.join(items)+foot)
