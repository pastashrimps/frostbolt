import React,{useState,useRef,useEffect,useMemo,createElement} from 'react'
import {host,useValue} from '@hermes/plugin-sdk'
import icons from './icons.json'
import styles from './style.css'

const wrap=(str,len=95)=>str && str.length>len?str.slice(0,len-1)+'…':str
const dt=stamp=>new Date(stamp).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})
const titleCase=s=>s?.charAt(0).toUpperCase()+s?.slice(1)
const labels={setup:'Verification approval',starting:'Starting',tests:'Designing examples',correct:'Checking a correction',catchup:'Checking the files',research:'Drafting the plan',design:'Reviewing the plan',approval:'Plan approval',
    objection:'Revision needed',question:'Question for you',build:'Building',repair:'One repair',review:'Independent QA',decision:'QA decision',
    diagnose:'Diagnosing',findings:'Findings ready',hold:'On hold',closed:'Closed','owner-build':'Your implementation'}
const actions={allow:['ShieldCheck','Run offline checks'],'allow-packages':['ShieldCheck','Fetch packages and run'],
    'allow-host':['ShieldAlert','Allow trusted Mac build'],skip:['ArrowRight','Skip extra tests'],'refresh-setup':['RefreshCw','Refresh request'],approve:['Check','Approve build'],'accept-plan':['Check','Accept plan'],'use-tree':['FolderOpen','Use this layout'],revise:['PenLine','Revise plan'],
    'owner-build':['FileCode2','I’ll implement'],answer:['Send','Answer planner'],diagnose:['Search','Diagnose'],
    submit:['ShieldCheck','Submit for QA'],retest:['RotateCcw','Retest only'],'reconcile-qa':['RotateCcw','Reconcile and retest'],
    repair:['FilePenLine','Authorize one repair'],accept:['Check','Accept'],'accept-gaps':['Check','Accept with gaps'],
    continue:['Play','Continue'],recover:['RotateCcw','Check recovery'],export:['FolderOpen','Retry export'],stop:['Square','Stop project']}
const mapStages=[
  ['FilePenLine','Draft plan','Planner','Read the project, propose a specific change and design examples from the goal.', ['catchup','research','tests','question']],
  ['ScanSearch','Review plan','Reviewer A','Challenge the proposal with a plausible wrong implementation.', ['design','objection']],
  ['UserRoundCheck','Plan approval','You','Approve only the named change or send a revision.', ['approval']],
  ['CodeXml','Build change','Builder','Record the baseline, check the draft and recheck any correction before independent QA.', ['build','repair','correct','owner-build']],
  ['Microscope','Independent QA','Reviewer B','Examine the actual files without the builder’s verdict.', ['review']],
  ['ShieldCheck','QA decision','You','Examine findings and coverage before deciding what to keep.', ['decision','diagnose','findings']]
]
const kindIcons={owner:'UserRoundCheck',hold:'CircleAlert',worker:'Bot',handoff:'Workflow',decision:'Hourglass',evidence:'ClipboardCheck',control:'Send',files:'FileCode2'}
const blank={events:[],history:[],controls:[],run:null}
function Icon({n,size=15}) {
  if(n==='mark')return <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
    <path d="M13 29 3 23V9L16 1l5 3m-1 24 9-5V9l-4-2" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/>
    <path d="M20 2 7 18h8l-3 13 14-18h-8z" fill="currentColor"/></svg>
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {(icons[n]||icons.Circle).map(([tag,p],i)=>createElement(tag,{...p,key:i}))}</svg>
}
function Button({icon,children,kind='',...props}){
  return <button className={'fb-btn '+kind} type="button" {...props}>{icon&&<Icon n={icon}/>}{children}</button>
}
function Chip({tone='',icon,children}){return <span className={'fb-chip '+tone}>{icon&&<Icon n={icon} size={12}/>}{children}</span>}
function Block({title,icon,end,children,extra=''}) {
  return <section className={'fb-block '+extra}>{title&&<header><b>{icon&&<Icon n={icon} size={16}/>}{title}</b>{end}</header>}
    {children}</section>
}
function Info({tone='blue',icon='Info',title,children}){
  return <div className={'fb-info '+tone}><Icon n={icon} size={16}/><div>{title&&<b>{title}</b>}{children}</div></div>
}
const fileCount=n=>n.toLocaleString()+' file'+(n===1?'':'s')
const bytesLabel=n=>n>=1048576?(n/1048576).toFixed(1)+' MiB':n>=1024?Math.round(n/1024)+' KiB':n+' B'
function Files({v,all=false}){
  const [query,setQuery]=useState(''), [page,setPage]=useState(0)
  const names=v.tree?.length?v.tree:!all&&v.targets?.length?v.targets:v.files
  const editable=useMemo(()=>new Set(v.targets||[]),[v.targets])
  const protectedSet=useMemo(()=>new Set(v.protected||[]),[v.protected])
  const newSet=useMemo(()=>new Set(v.added||[]),[v.added])
  const filtered=query.trim()?names.filter(n=>n.toLowerCase().includes(query.trim().toLowerCase())):names
  const size=12, offset=Math.min(page,Math.max(0,Math.ceil(filtered.length/size)-1))*size
  return <div className="fb-inventory">
    {(v.whole||v.files.length>3)&&<div className="fb-badges">
     <Chip icon="FolderOpen" tone="blue">{fileCount(v.files.length)} indexed</Chip>
     {v.fileBytes!=null&&<small>{bytesLabel(v.fileBytes)}{v.media?' · '+v.media+' media':''}</small>}
     {!!v.targets?.length&&<small>{v.targets.length} edit targets</small>}
    </div>}
    {!!v.patterns?.length&&!all&&<Info title="Review the expanded targets" icon="ScanSearch">The planner used {v.patterns.join(', ')}. Only the {v.targets.length} exact paths listed here can be edited.</Info>}
    {names.length>size&&<input type="search" placeholder="Filter paths" aria-label="Filter paths" value={query}
      onChange={e=>{setQuery(e.target.value);setPage(0)}}/>}
    <div className="fb-files">{filtered.slice(offset,offset+size).map(name=>
      <span key={name}><Icon n={protectedSet.has(name)?'LockKeyhole':'FileCode2'}/><code>{name}</code>
        {newSet.has(name)?<small>New</small>:all&&editable.has(name)?<small>Target</small>:protectedSet.has(name)?<small>Protected</small>:null}</span>)}
      {!filtered.length&&<small>No matching files</small>}</div>
    {filtered.length>size&&<div className="fb-between"><Button icon="ArrowLeft" kind="icon" aria-label="Previous files" disabled={!offset} onClick={()=>setPage(offset/size-1)}/>
      <small>{offset+1}–{Math.min(filtered.length,offset+size)} of {filtered.length}</small>
      <Button icon="ArrowRight" kind="icon" aria-label="Next files" disabled={offset+size>=filtered.length} onClick={()=>setPage(offset/size+1)}/></div>}
    {v.whole&&Object.keys(v.excluded||{}).length>0&&<details><summary>Excluded files and folders</summary>
      {Object.entries(v.excluded).map(([label,n])=><div className="fb-between" key={label}><p>{titleCase(label)}</p><b>{n}</b></div>)}
      <small>Each skipped folder counts once. Excluded material is outside worker access and the private export.</small>
    </details>}
  </div>
}
function PathBox({path,ctx,label='Show in Finder'}){
  const [error,setError]=useState('')
  return <div className="fb-path"><code>{path}</code>
    <Button kind="text" icon="FolderOpen" onClick={async()=>{try{if(await ctx.os.revealPath(path))return}catch{} setError('Use the path above in Finder.')}}>{label}</Button>
    {error&&<small>{error}</small>}</div>
}
function TestSetup({folder,send,locked}){
  const [name,label]=useState(''),[entry,pick]=useState(''),[extra,protect]=useState('')
  const [minimum,count]=useState(''),[report,format]=useState('auto')
  const [tools,setTools]=useState(''),[runner,setRunner]=useState('auto'),[timeout,setSeconds]=useState('')
  const clean=v=>v.trim().replace(/[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]+/g,' ')
  const ready=!locked&&(!timeout||(/^[1-9]\d{0,2}$/.test(timeout)&&Number(timeout)<=600))&&clean(folder)&&clean(entry)&&/^[a-z0-9][a-z0-9-]{0,62}$/.test(name)&&/^[1-9]\d{0,6}$/.test(minimum)
  function prepare(){
    if(!ready)return
    const lines=['Frostbolt: test-setup '+name,'Workspace: '+clean(folder),'Entry: '+clean(entry),'Minimum: '+minimum]
    if(report!=='auto')lines.push('Report: '+report)
    if(runner==='program')lines.push('Runner: program')
    if(clean(tools))lines.push('Tools: '+clean(tools))
    if(timeout)lines.push('Timeout: '+timeout)
    if(clean(extra))lines.push('Protect: '+clean(extra))
    send(lines.join('\n'))
  }
  return <details><summary>Advanced · register a recurring project test</summary>
    <p>Optional for a permanent Iceblock procedure. Ordinary project checks are prepared automatically and approved in chat.</p>
    <div className="fb-buttons">
      <Button icon="ScanSearch" disabled={locked||!clean(folder)} onClick={()=>send('Frostbolt: test-list '+clean(folder))}>Find test files in chat</Button>
      <Button icon="FolderOpen" disabled={locked||!clean(folder)} onClick={()=>send('Frostbolt: apple '+clean(folder))}>Find Apple targets</Button>
    </div>
    <label>Test ID<input value={name} maxLength={63} placeholder="book-labels" onChange={e=>label(e.target.value)}/></label>
    <small>Use lowercase letters, numbers and hyphens. Choose an unused ID or match an already reviewed example set.</small>
    <label>Test script in this folder<input value={entry} placeholder="tests/test_books.py" onChange={e=>pick(e.target.value)}/></label>
    <label>Test report<select value={report} onChange={e=>format(e.target.value)}>
      <option value="auto">{runner==='program'?'Executable · JSON counts':'Python unittest or Node counts'}</option>
      <option value="counts">JSON counts</option>
    </select></label>
    <label>Minimum tests that must pass<input type="number" min="1" max="9999999" placeholder="2" value={minimum} onChange={e=>count(e.target.value)}/></label>
    <label>Other fixed test paths, separated by commas<input placeholder="tests/cases.json, docs/rule.md" value={extra} onChange={e=>protect(e.target.value)}/></label>
    <small>Include test helpers and fixtures to protect them from edits. Leave changing application files out of this list.</small>
    <details className="fb-advanced"><summary>Additional tools and runner</summary>
      <p>Use these only for an existing test you have reviewed. Automatic example and proof checks need no setup.</p>
      <label>Tools for this test<input placeholder="lean, lake, z3" value={tools} onChange={e=>setTools(e.target.value)}/></label>
      <small>Available names include lean, lake, elan, z3, node, playwright, chromium, swift, swift-test, xcodebuild, xcresulttool, lldb and xctrace. The preview lists their paths.</small>
      <div className="fb-row2"><label>Runner<select value={runner} onChange={e=>setRunner(e.target.value)}>
        <option value="auto">Python or Node</option><option value="program">Executable script</option>
      </select></label>
      <label>Timeout in seconds<input type="number" min="1" max="600" placeholder="60" value={timeout} onChange={e=>setSeconds(e.target.value)}/></label></div>
      {runner==='program'&&<Info tone="amber" icon="ShieldAlert" title="Runs as your account">After approval the script runs automatically in this checkout. It must be executable and report JSON counts for passed, failed and skipped tests.</Info>}
    </details>
    <Button icon="Microscope" disabled={!ready} onClick={prepare}>Preview test</Button>
  </details>
}
function TestPreview({item,locked,send,ctx}){
  const [reviewer,sign]=useState(''),[proof,paste]=useState(''),[yes,confirm]=useState(false)
  const input=item.inputs,spec=input.native
  const ok=yes&&proof===item.fingerprint&&reviewer.trim()&&!/[<>\x60\r\n\v\f\x1c-\x1e\x85\u2028\u2029]/.test(reviewer)
  return <div className="fb-start fb-test-preview">
    <Block icon="ShieldCheck" title="Review Iceblock test" end={<Chip tone="amber">Inactive</Chip>}>
      <div className="fb-pad">
        <b>{input.feature} · {spec.runner} · {spec.format}</b>
        <Info tone="amber" title="Trusted code only" icon="ShieldAlert">Enabling allows automatic execution as your account, including imported project code that may change. Review the script and dependencies first. This is not a sandbox.</Info>
        <PathBox path={input.root+'/'+spec.entry} ctx={ctx} label="Reveal test script"/>
        <p>At least {spec.min_passed} passing · 0 skips · {spec.timeout} seconds. {input.checked_feature?'Includes the reviewed example set.':'The wider behavior remains untested without approved examples.'}</p>
        {spec.env?.FROSTBOLT_TOOL_SET&&<div className="fb-proof">
          <b>Requested tools · {spec.env.FROSTBOLT_TOOL_SET.split(',').join(', ')}</b>
          <pre>{Object.entries(spec.env).filter(([k])=>k.startsWith('FROSTBOLT_')&&k!=='FROSTBOLT_CHECKOUT_ID').map(([k,v])=>k+' = '+v).join('\n')}</pre>
          <small>A change to a selected tool invalidates this review.</small>
        </div>}
        <div><small>Launch arguments</small><pre>{JSON.stringify(item.argv,null,2)}</pre></div>
        <details><summary>Protected inputs and verifier hashes</summary><pre>{JSON.stringify(input,null,2)}</pre></details>
        <div className="fb-path"><small>Procedure fingerprint</small><code>{item.fingerprint}</code></div>
        <label>Reviewed fingerprint<input autoComplete="off" value={proof} placeholder="Paste the reviewed 64 characters" onChange={e=>paste(e.target.value.trim())}/></label>
        {proof&&proof!==item.fingerprint&&<small>The fingerprints do not match.</small>}
        <label>Independent reviewer<input autoComplete="off" maxLength={128} value={reviewer} placeholder="Reviewer name" onChange={e=>sign(e.target.value)}/></label>
        <label className="fb-inline"><input type="checkbox" checked={yes} onChange={e=>confirm(e.target.checked)}/>I confirm this review and authorize future runs in this checkout.</label>
        <Button icon="ShieldCheck" kind="primary wide" disabled={locked||!ok} onClick={()=>send('Frostbolt: test-enable '+item.id+' '+proof+' '+reviewer.trim())}>Enable reviewed test</Button>
        <Button kind="text" disabled={locked} onClick={()=>send('Frostbolt: test-discard '+item.id)}>Discard test preview</Button>
      </div>
    </Block>
  </div>
}
function Empty({send,locked,compact,back,sid,history,choose,ctx,preview}){
  const [goal,setGoal]=useState(''), [form,setForm]=useState('auto'), [mode,setMode]=useState('start')
  const [target,setTarget]=useState('new'), [folder,setFolder]=useState(''), [files,setFiles]=useState('')
  const [terms,setTerms]=useState(''), [manual,setManual]=useState(false), [feature,setFeature]=useState('')
  const existing=target!=='new'
  const pilot=mode==='autopilot', editing=['start','guided','autopilot'].includes(mode)
  const [repair,setRepair]=useState('draft')
  useEffect(()=>{if(preview?.inputs?.root&&!folder.trim()){
    setFolder(preview.inputs.root);setTarget('direct');setMode('qa')
  }},[preview?.id])
  const [each,requireEach]=useState(false),[runtime,allowRuntime]=useState(true)
  const [narrow,setNarrow]=useState(false), [add,setAdd]=useState(''), [tree,setTree]=useState(''), [folderError,showError]=useState('')
  const blocked=locked||!goal.trim()||(pilot&&(target==='direct'||manual||!runtime))||(existing&&(!folder.trim()||(narrow&&!files.trim())))
  async function pickFolder(){
    showError('')
    try {
      const previous=new Set((await ctx.files.folders()).map(f=>f.id))
      const result=await ctx.files.requestFolder()
      if(!result?.ok){showError('Choose an accessible project folder or paste its path.');return}
      const picked=result.folder
      if(!picked)return
      if(!previous.has(picked.id)){
        let removed=false
        try{removed=await ctx.files.release(picked.id)}catch{}
        if(!removed){showError('Review this folder grant in Settings → Capabilities → Plugins. Frostbolt only needs the path.');return}
      }
      if(picked.path)setFolder(picked.path)
    }catch{showError('Paste the folder path here instead.')}
  }
  const example='Build a reading list with a title field and an Add book button. Start with an empty list. Add a trimmed title on click. Ignore blank or whitespace-only titles. Each duplicate title can be marked finished independently.'
  function exampleProject(kind,prompt,paths=''){
    setTree(paths)
    setGoal(prompt);setTarget('new');setForm(kind);setMode(pilot?'autopilot':'start')
    setTerms('');requireEach(false);allowRuntime(true);setManual(false);setRepair('draft')
  }
  function start(){
    if(blocked)return
    // Form fields cannot inject chat-only project directives through line breaks.
    const singleLine=s=>s.replace(/[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]+/g,' ').trim()
    let parts=[['Frostbolt:',mode,!existing&&form!=='auto'?form:'',singleLine(goal)].filter(Boolean).join(' ')]
    if(existing)parts.push((target==='direct'?'Workspace: ':'Copy from: ')+singleLine(folder))
    if(existing&&narrow)parts.push('Files: '+singleLine(files))
    if(!existing&&form==='project'&&tree.trim())parts.push('Files: '+singleLine(tree))
    if(target==='copy'&&editing&&add.trim())parts.push('Add: '+singleLine(add))
    if(terms.trim())parts.push((each?'Expect each: ':'Expect: ')+singleLine(terms))
    if(manual)parts.push('Handoffs: manual')
    if(mode!=='plan'&&!runtime)parts.push('Testing: source')
    if(target==='direct'&&mode!=='plan'&&runtime&&feature.trim())parts.push('Feature: '+singleLine(feature))
    if(editing&&runtime&&!manual&&repair==='manual')parts.push('Repairs: manual')
    if(editing&&runtime&&!manual&&target==='direct'&&repair==='auto')parts.push('Repairs: auto')
    send(parts.join('\n'))
  }
  return <div className="fb-start">
    <div className="fb-welcome"><div className="fb-icontrail">
        {['FilePenLine','ScanSearch','UserRoundCheck','CodeXml','Microscope','ShieldCheck'].map((n,i)=>
          <React.Fragment key={n}>{i>0&&<i/>}<span className={i===2||i===5?'owner':''}><Icon n={n} size={18}/></span></React.Fragment>)}
        </div>
        <h2>Start a project</h2>
        <p>Describe your goal. Iceblock chooses the tools, prepares the tests and asks in chat when permission is needed.</p>
    </div>
    <Block extra="fb-form"><div className="fb-pad">
      <label>What should we make or check?
        <textarea rows={compact?4:3} maxLength={1450} placeholder="Build a reading list with an Add book button and a way to mark a book as finished." value={goal} onChange={e=>setGoal(e.target.value)}/></label>
      <div className="fb-buttons fb-samples"><button className="fb-link" onClick={()=>exampleProject('web',example)}>Use the reading list example</button>
        <button className="fb-link" onClick={()=>exampleProject('python','Write clamp_score(score) in main.py. Clamp integer scores to the range 0–100 and preserve every in-range value. Use a standalone function without imports.')}>Try an integer rule</button>
        <button className="fb-link" onClick={()=>exampleProject('lean','Prove a Lean 4 theorem in Proof.lean. Use exactly the statement `theorem add_zero_local (x : Nat) : x + 0 = x`. Use import Std and prove it by rfl.')}>Try a Lean proof</button>
        <button className="fb-link" onClick={()=>exampleProject('project','Build an integer freight pricing engine in Python. For any integers units, zones and discount, freight(units, zones, discount) returns cents. Nonpositive units ship for 0. Otherwise start at 125, add 17 per unit for the first 10, 11 per unit for the next 30, then 7 per remaining unit. Add 23 per zone, treating negative zones as zero. Subtract the discount clamped to 0 through 200 cents, then clamp the final price to 90 through 2500. Use a pure standalone function without imports. Verify the boundaries and the pricing rule over all integers. Deliver just freight.py and a unittest test suite in test_freight.py. Include tier cutovers, negative inputs, both price caps, an uncapped positive zone and an interior discount. Test totals above the cap with a nonzero discount and cover negative units. Calculate discounts before applying the price cap. No external dependencies.','freight.py, test_freight.py')}>Try freight pricing</button></div>
      <div className="fb-row2">
        <label>Workflow<select value={mode} onChange={e=>{setMode(e.target.value);if(e.target.value==='autopilot'){setManual(false);allowRuntime(true);setRepair('draft')}if(e.target.value==='qa'&&target==='new')setTarget('copy')}}>
          <option value="start">Plan & build</option><option disabled={target==='direct'} value="autopilot">Private Autopilot</option><option value="plan">Plan only</option><option value="guided">Clarify first</option>
          <option value="qa">Review project</option><option value="diagnose">Diagnose</option></select></label>
        <label>Project<select value={target} onChange={e=>{setTarget(e.target.value);setRepair('draft')}}>
          {mode!=='qa'&&<option value="new">New project</option>}<option value="copy">Private copy</option><option disabled={pilot} value="direct">In place</option></select></label>
      </div>
      {pilot&&<Info icon="Workflow" title="Private Autopilot">Frostbolt can choose a reviewed layout and build in private. For new work it may revise the tests once before coding. Questions, unresolved concerns and final acceptance come to you.</Info>}
      {!existing?<><label>Output<select value={form} onChange={e=>setForm(e.target.value)}>
         <option value="auto">Choose from my request</option><option value="project">Multi-file project</option>
         <option value="web">Web app · index.html</option><option value="site">Website · HTML, CSS and JS</option>
         <option value="python">Python · main.py</option><option value="lean">Lean 4 · Proof.lean</option><option value="javascript">JavaScript · main.js</option>
         <option value="typescript">TypeScript · main.ts</option><option value="document">Document · README.md</option>
         <option value="json">Data · data.json</option></select></label>
         {form==='project'&&<><label>New paths, separated by commas<input placeholder="README.md, src/main.py, tests/test_main.py" value={tree} onChange={e=>setTree(e.target.value)}/></label>
         {editing&&<small>Leave blank for the Planner to propose the file tree. {pilot?'Autopilot can use a reviewed layout.':'You choose the layout before reviewing the build plan.'}</small>}</>}</>:
      <><label>Project folder
         <span className="fb-picker"><input placeholder="~/Documents/ReadingList" value={folder} onChange={e=>setFolder(e.target.value)}/>
           {ctx?.files?.requestFolder&&ctx.files.folders&&ctx.files.release&&<Button kind="icon" icon="FolderOpen" aria-label="Choose project folder" onClick={pickFolder}/>}</span>
       </label>{folderError&&<small>{folderError}</small>}
       <div className="fb-segment fb-scope">
        <button type="button" aria-pressed={!narrow} onClick={()=>setNarrow(false)}>Whole project</button>
        <button type="button" aria-pressed={narrow} onClick={()=>setNarrow(true)}>Choose files</button>
       </div>
       {narrow?<label>Relative paths, separated by commas<input placeholder="index.html, src/app.js" value={files} onChange={e=>setFiles(e.target.value)}/></label>:
        <small>Index supported sources in subfolders and preserve media. Skip hidden files, ignored paths, links, common credential files and build folders. Choose a folder you trust.</small>}
       {target==='copy'&&editing&&<details><summary>Add new files</summary>
         <label>New paths for the private copy<input value={add} placeholder="src/menu.js, docs/menu.md" onChange={e=>setAdd(e.target.value)}/></label>
       </details>}</>}
      {mode!=='plan'&&<Info title="Iceblock runs automatically" icon="Microscope">
        {runtime&&!manual?'Builds a verification procedure for supported private projects. Extra project tests and downloads need your decision in chat. ':runtime?'With manual handoffs, source and file checks run without a separate test designer. ':'Only file and source checks will run. '}
        {editing&&runtime&&!manual&&repair!=='manual'?'One failing draft can be corrected automatically. ':''}
        {target==='direct'&&runtime?'Matching reviewed project tests also run as your account.':''}
      </Info>}
      <details><summary>Verification tools</summary>
        <p>Hypothesis tries inputs against a rule. Z3 looks for counterexamples in integer models. Lean checks precise mathematical statements and lists their assumptions.</p>
        <div className="fb-buttons">
          <Button disabled={locked} icon="Microscope" onClick={()=>send('Frostbolt: tools')}>Check tools in chat</Button>
          <Button disabled={locked} icon="ClipboardCheck" onClick={()=>send('Frostbolt: bench')}>Run Iceblock benchmark</Button>
        </div>
        <small>Both use local samples. Open Evidence → Checks for the results of your project, or type <code>Frostbolt: proofs</code> in its chat.</small>
      </details>
      {target==='direct'&&mode!=='plan'&&<TestSetup {...{folder,send,locked}}/>}
      {target==='direct'&&mode!=='plan'&&<label className="fb-inline"><input type="checkbox" checked={runtime} onChange={e=>{allowRuntime(e.target.checked);setRepair('draft')}}/>Run matching reviewed tests and isolated examples</label>}
      <details><summary>Checks and handoffs</summary>
        <label>Required text, separated by |<input value={terms} placeholder="Add book | Finished" onChange={e=>setTerms(e.target.value)}/></label>
        {terms.trim()&&<label className="fb-inline"><input type="checkbox" checked={each} onChange={e=>requireEach(e.target.checked)}/>Require the text in every {editing?'edit target':'selected file'}</label>}
        {target==='direct'&&mode!=='plan'&&runtime&&<label>Limit to one approved Iceblock feature<input placeholder="Auto-detect all applicable tests" value={feature} onChange={e=>setFeature(e.target.value)}/></label>}
        {target!=='direct'&&mode!=='plan'&&!pilot&&<label className="fb-inline"><input type="checkbox" checked={runtime} onChange={e=>{allowRuntime(e.target.checked);setRepair('draft')}}/>Run isolated examples</label>}
        {editing&&runtime&&!manual&&<label>Automatic repair<select value={repair} onChange={e=>setRepair(e.target.value)}>
          <option value="draft">One draft correction</option>
          {target==='direct'&&<option value="auto">One draft or verified repair</option>}
          <option value="manual">Ask me first</option></select></label>}
        {target==='direct'&&editing&&runtime&&!manual&&repair==='auto'&&<Info tone="amber" title="Includes in-place repair">Approving a plan also authorizes one repair for a verified Iceblock failure if the draft did not use the attempt. Fresh QA follows.</Info>}
        {!pilot&&<label className="fb-inline"><input type="checkbox" checked={manual} onChange={e=>{setManual(e.target.checked);setRepair('draft')}}/>Pause between workers</label>}
      </details>
      {target==='direct'&&<Info tone="amber" icon="ShieldAlert" title="Use a trusted checkout">Frostbolt fingerprints the whole checkout. {['start','guided'].includes(mode)?'Approving the plan lets the builder change these files in place.':'No builder will run.'}</Info>}
      <Button icon="ArrowRight" kind="primary wide" onClick={start} disabled={blocked}>Start in this chat</Button>
      <small className="fb-inline"><Icon n="LockKeyhole" size={13}/>{target==='direct'?'Only approved plan targets can change.':'Private workspace. Nothing is published.'}</small>
    </div></Block>
    {back&&<Button onClick={back} icon="ArrowLeft" kind="text">Back to the last project</Button>}
    <details className="fb-help"><summary>Prefer to type in chat?</summary>
      <p>Use <code>Frostbolt: autopilot web</code> followed by your goal to delegate a private build. Use <code>Frostbolt: start</code> for plan approval. While a worker is busy, steer it here.</p>
      <p><code>Frostbolt: procedure</code> shows what will count as a pass. Use <code>Frostbolt: tests</code> for the generated examples and gaps. Use <code>Frostbolt: proofs</code> for each rule, counterexample and theorem. Use <code>Frostbolt: setup</code> for the proposed checks, permissions and gaps.</p></details>
  </div>
}


function activeStep(v) {
  if(v.phase==='closed')return v.outcome==='Plan accepted'?2:v.outcome==='Stopped'?-1:v.kind==='diagnose'?5:5
  if(v.phase==='setup')return v.setupRequest?.next==='build'||v.setupRequest?.next==='repair'?3:v.kind==='diagnose'?5:4
  if(v.phase==='tests'&&v.kind==='qa')return 0
  let stage=mapStages.findIndex(s=>s[4].includes(v.phase))
  if(stage<0)stage=mapStages.findIndex(s=>s[4].includes(v.workers.at(-1)?.role))
  return Math.max(0,stage)
}
function StepMap({v,select,selected}){
  const step=activeStep(v)
  const mini=v.kind==='plan'?[0,1,2]:v.kind==='qa'?[0,4,5]:v.kind==='diagnose'?[0,5]:[0,1,2,3,4,5]
  const stage=i=>{
    const currentSetup=v.phase==='setup'&&i===step
    if(currentSetup)return ['ShieldCheck','Prepare tests','You','Review the detected tools and allow or skip the extra tests in this chat.',mapStages[i][4]]
    if(i===0&&['qa','diagnose'].includes(v.kind))return ['FileSearch','Check files','Altertime','Inspect the selected files and identify the checks that fit the project.',mapStages[0][4]]
    if(v.kind==='diagnose'&&i===5)return ['Search','Diagnosis','Diagnostician','Examine the observations and suggest a next check.',mapStages[5][4]]
    return mapStages[i]
  }
  const nodes=mini.map((i,index)=>{
    let [icon,title,who,duty,roles]=stage(i)
    if(i===2&&v.autopilot){title='Plan check';who='Autopilot'}
    if(i===0&&v.phase==='tests'){title='Design tests';who='Test designer'}
    if(i===3&&v.phase==='correct'){title='Correct draft';who='Draft repair'}
    const worker=v.workers.filter(w=>w.round===v.round&&roles.includes(w.role)).at(-1)
    const current=i===step&&v.phase!=='closed'
    const done=!current&&((i<step&&v.phase!=='hold')||(worker?.status==='done')||(v.phase==='closed'&&step>=i))
    const held=current&&(!v.running||v.attention)
    const state=current?(held?'now':'live'):done?'done':'later'
    const owner=i===2||i===5
    let label=current?(v.running?'Working':v.paused?'Paused':v.phase==='hold'?'On hold':'Your decision'):done?'Complete':'Waiting'
    if(v.phase==='closed'&&!done)label='Stopped'
    return <button type="button" key={i} onClick={()=>select(selected===i?null:i)} className={'fb-node p'+i+' '+state} aria-pressed={selected===i} aria-label={title+' · '+label}>
      <span className="fb-node-first"><i><Icon n={icon} size={18}/></i><code>{String(index+1).padStart(2,'0')}</code></span>
      <span className="fb-node-title"><b>{i===3&&v.phase==='repair'?'Repair':title}</b>
         <small>{who}</small></span>
      <span className="fb-node-status"><Icon n={current?(held?'Hourglass':'CircleDot'):done?'CircleCheck':'CircleDashed'} size={13}/>{label}</span>
      {i!==mini.at(-1)&&<i className="fb-edge"><Icon n={mini.length<4?'ArrowRight':i===2?'ArrowDown':i>2?'ArrowLeft':'ArrowRight'} size={16}/></i>}
    </button>
  })
  return <Block title="Agent handoffs" icon="Workflow" end={<small className="fb-inline"><Icon n="Users" size={14}/>One at a time</small>}>
    <div className={'fb-map '+(mini.length<4?'smallmap map'+mini.length:'')}>{nodes}</div>
    {selected!==null?<div className="fb-inspect">
      <div className="fb-between"><b>{stage(selected)[1]}</b><Button kind="icon" icon="X" aria-label="Close details" onClick={()=>select(null)}/></div>
      <p>{selected===2&&v.autopilot?'A private build needs a clear review. A new project can get one test revision and a fresh review. Other objections come to you.':stage(selected)[3]}</p>
      {v.workers.filter(w=>w.round===v.round&&mapStages[selected][4].includes(w.role)).map(w=>
       <div key={w.job} className="fb-worker"><div className="fb-between"><b>{w.label}</b><code>{w.host||'Reserved'}</code></div>
         <small>{w.model}{w.calls?' · '+w.calls+' calls':''}{w.guide?' · '+w.guide:''}</small>
         <BriefSize worker={w}/>
         <p>{w.note||w.duty}</p></div>)}
      {selected===2&&v.plan&&<p>{v.plan}</p>}
      {selected===5&&v.result&&<p>Iceblock · {v.result.outcome} · {v.result.reason}</p>}
    </div>:<footer><small className="fb-inline"><Icon n="Eye" size={14}/>Select a step to inspect the handoff.</small></footer>}
  </Block>
}
function Feed({data,short,open}){
  const [filter,setFilter]=useState('all')
  const list=short?data.events.slice(0,4):data.events.filter(e=>filter==='all'||filter===e.kind||filter==='worker'&&e.kind==='handoff')
  return <Block title={short?'Latest activity':'Project activity'} icon="History" end={short?<Button kind="text" icon="ArrowUpRight" onClick={open}>View all</Button>:
    <select value={filter} onChange={e=>setFilter(e.target.value)} aria-label="Activity filter">
     {[['all','All activity'],['worker','Workers'],['owner','Decisions'],['control','Controls'],['evidence','Checks']].map(([a,b])=><option key={a} value={a}>{b}</option>)}</select>}>
     <div className="fb-log">{list.map(e=><div key={e.seq}>
       <span className={'fb-square '+(e.kind==='decision'||e.kind==='hold'?'amber':e.kind==='control'?'blue':'')}><Icon n={kindIcons[e.kind]||'Circle'} size={14}/></span>
       <div><b>{e.title}</b><small>{e.actor}{!short&&e.job?' · '+e.job.slice(0,8):''}</small>{!short&&e.detail&&<p>{e.detail}</p>}</div>
       <time dateTime={new Date(e.stamp).toISOString()}>{dt(e.stamp)}</time></div>)}
       {!list.length&&<p className="fb-pad">No matching events yet.</p>}</div>
  </Block>
}
function SteeringClock({until,extended,control,locked}){
  const [time,tick]=useState(Date.now())
  useEffect(()=>{const h=setInterval(()=>tick(Date.now()),250);return()=>clearInterval(h)},[])
  const left=Math.max(0,Math.ceil((until-time)/1000))
  return <div className="fb-timer">
    <small>{left?left+'s to steer':'Closing steering…'}</small>
    {!extended&&<Button kind="text" disabled={!left||locked} onClick={()=>control('extend')}>More time</Button>}
    <Button kind="text" disabled={!left||locked} onClick={()=>control('now')}>Skip wait</Button>
  </div>
}
function BriefSize({worker}){
  if(!Number.isInteger(worker?.briefChars)||worker.briefChars<=0)return null
  return <small title="Initial project brief only. Hermes instructions and later pages add context. Characters and tokens use different units.">Initial brief · {worker.briefChars.toLocaleString('en-US')} characters</small>
}
function WorkerTime({started,stopping,limit}){
  const [time,tick]=useState(Date.now())
  useEffect(()=>{const h=setInterval(()=>tick(Date.now()),1000);return()=>clearInterval(h)},[])
  if(!Number.isFinite(started)||started<=0||started>time+3000)return null
  const seconds=Math.max(0,Math.floor((time-started)/1000))
  return <small className="fb-worker-time">{Math.floor(seconds/60)}m {String(seconds%60).padStart(2,'0')}s elapsed · {stopping?'Waiting for Hermes to confirm the stop':Number.isInteger(limit)&&limit>0?limit+' min per worker':'Preparing assignment'}</small>
}
function Live({v,data,control,locked}){
  const [note,type]=useState('')
  const worker=v.workers.find(w=>w.job===v.job)
  const last=data.controls.find(c=>c.job===v.job&&c.op==='steer')
  const paused=data.controls.find(c=>c.job===v.job&&['pause','auto','manual'].includes(c.op))
  const stopped=worker?.status==='stopping'||data.controls.some(c=>c.job===v.job&&c.op==='stop')
  const extended=data.controls.some(c=>c.job===v.job&&c.op==='extend')
  const closed=stopped||worker?.steering==='closed'
  const waiting=!stopped&&worker?.steering==='open'
  if(!v.job||!worker)return <div className="fb-pad">Preparing the next handoff…</div>
  return <div className="fb-pad">
      <div className="fb-between"><h3>{worker.label}</h3><Chip tone="blue" icon="CircleDot">{stopped?'Stopping':worker.status==='reserved'?'Starting':'Working'}</Chip></div>
      {v.whole&&<small>{fileCount(v.files.length)} indexed · {v.media||0} media</small>}
      {worker.access&&<div className="fb-badges"><Chip tone="blue" icon="Eye">{worker.access.opened} opened</Chip>
        {worker.access.staged>0&&<Chip>{worker.access.staged} staged</Chip>}
        {worker.access.changes>0&&<Chip>{worker.access.reviewed}/{worker.access.changes} diffs</Chip>}</div>}
      <p>{worker.duty}</p><small className="fb-subtle">{worker.host} · {worker.model}</small>
      <WorkerTime started={worker.limitStarted||worker.started} stopping={stopped} limit={worker.limitMinutes}/>
      <BriefSize worker={worker}/>
      {waiting&&data.steeringWindow&&<SteeringClock until={worker.steerUntil} extended={extended} control={control} locked={locked||stopped}/>}
      {waiting&&!data.steeringWindow&&<Info title="Panel update available">You can send guidance now. After this turn, type <code>Frostbolt: refresh panel</code> to enable the timing controls.</Info>}
      {!closed?<><label>Steer this worker<textarea value={note} maxLength={1200} onChange={e=>type(e.target.value)} placeholder="Add a constraint or point out a missed case…" rows="3"/></label>
      <Button kind="primary wide" icon="Send" disabled={!note.trim()||locked||stopped}
        onClick={async()=>{if(await control('steer',note.trim()))type('')}}>Send guidance</Button></>:
       <Info title={stopped?'Stop requested':'Steering window closed'}>{stopped?(worker.stopReason?worker.stopReason+'. ':'')+'A late answer will be discarded. Check Activity for confirmation.':'Waiting for the worker to return. Check Activity for any new handoffs or file reads.'}{note.trim()&&<p>Unsent draft · {note}</p>}</Info>}
      {last&&<Info icon={last.state==='received'?'CheckCheck':'Clock'} title={({queued:'Queued',sent:'Waiting for pickup',received:'Worker picked up your note',refused:'Worker could not take this note'})[last.state]||last.state}>{last.message}</Info>}
      {paused?.op==='pause'&&<Info tone="amber" icon="Pause">The current worker can finish. The next handoff will wait.</Info>}
      <Button icon="Pause" kind="wide" disabled={locked||stopped||paused?.op==='pause'} onClick={()=>control('pause')}>Pause after this worker</Button>
      <small>{!closed&&'More time extends steering only. Sending a note closes the window. '}Changes to the approved scope need a new plan.</small>
  </div>
}
function CheckList({checks}){
  if(!checks?.length)return null
  return <div className="fb-inventory">{checks.map(t=><article className="fb-checks" key={t.id}>
    <div className="fb-between"><b>{t.label}</b><Chip tone={t.host||t.download.length?'amber':'blue'}>{t.host?'Mac account':t.download.length?'Download':'Offline'}</Chip></div>
    <p>{t.why}</p>
    <pre>{t.root!=='.'?t.root+'  →  ':''}{t.command}</pre>
    <small>{t.minimum?'At least '+t.minimum+' passing · no failures or skips':'Successful build required'} · {t.seconds}s</small>
    {t.extra.length>0&&<p>Additional tools · {t.extra.join(', ')}</p>}
    {t.entries.length>4&&<details><summary>All {t.entries.length} test files</summary><pre>{t.entries.join('\n')}</pre></details>}
    {t.packages.length>0&&<details open={t.download.length>0}><summary>{t.packages.length} packages · {t.download.length} download</summary>
      <pre>{(t.download.length?t.download:t.packages).join('\n')}</pre></details>}
  </article>)}</div>
}
function Setup({v,permission=false}){
  const plan=v.setup, req=v.setupRequest
  if(!plan||permission&&!req)return null
  const edits=plan.testDraft?.changes
  const note=edits?.length>0&&<Info tone="amber" title="New test draft">
    <p>Iceblock corrected these expected values using the frozen rule before running tests. Existing tests are unchanged. These values cannot independently confirm the rule.</p>
    {edits.map((e,i)=><p key={i}>{e.file} · line {e.line} · <code>{e.call}({e.args.join(', ')})</code> · {e.proposed} → {e.expected}</p>)}
  </Info>
  if(!permission)return <details><summary>Verification setup · {plan.state}</summary>
    {note}
    {plan.automatic.map(s=><p key={s}>{s}</p>)}
    <CheckList checks={plan.checks}/>
    {!!plan.gaps.length&&<Info tone="amber" title="Coverage gaps">{plan.gaps.map((s,i)=><p key={i}>{s}</p>)}</Info>}
  </details>
  return <>
    <h3>Allow these project checks?</h3>
    <p>Iceblock selected the tools and prepared the test plan. Each run starts from a fresh copy of {req.count} indexed {req.count===1?'file':'files'}.</p>
    <Info tone={req.host?'amber':'blue'} icon={req.host?'ShieldAlert':'ShieldCheck'} title={req.host?'Trusted Mac build':'Offline test processes'}>
      {req.host?'The build runs code as your account outside the sandbox. It can access files, services or the network. Allow only a project you trust.':
        'The tests run inside the local macOS sandbox. Network access is blocked during testing.'}
    </Info>
    {req.online&&<Info tone="amber" icon="ShieldAlert" title="Public package downloads">Only the listed package names and versions go to the public registries. No project files, credentials or install scripts.</Info>}
    {note}
    <CheckList checks={req.checks}/>
    <details><summary>What this covers</summary>
      <p>This revision and fresh retests. Any changed test, tool, dependency or permission requires a new check.</p>
      <code>{v.project}</code>
      {req.editable.length>0&&<><p>Includes the planned edits and draft correction to these files</p><pre>{req.editable.join('\n')}</pre></>}
      <small>Source snapshot · <code>{req.files}</code></small>
    </details>
    <small>{Date.now()>=req.expires?'Request expired. Refresh to review it again.':'Valid until '+dt(req.expires)+'.'} Skip to continue without extra tests. Acceptance and export stay with you.</small>
  </>
}
function ProjectChecks({rows}){
  if(!rows?.length)return null
  return <div className="fb-inventory">{rows.map(t=><article className="fb-checks" key={t.run}>
    <div className="fb-between"><b>{t.label}</b>
      <Chip tone={['TESTED','BUILT'].includes(t.status)?'green':t.status==='FAILED'?'red':'amber'}>{t.status}</Chip></div>
    {t.passed!=null&&<p>{t.passed} passed · {t.failed} failed · {t.skipped} skipped{t.errors?' · '+t.errors+' errors':''}</p>}
    <p>{t.reason}</p>{t.finding&&<pre>{t.finding}</pre>}
    <details><summary>{t.reproduced?'Replayed failure':'Project test receipt'}</summary>
      <pre>{t.command}</pre><small>Test run · <code>{t.run}</code></small>
      <p>Snapshot · <code>{t.subject}</code></p><p>Permission · <code>{t.approval}</code></p>
    </details>
  </article>)}</div>
}

function Procedure({plan,report,expanded=false}){
  if(!plan)return null
  const snapshot=plan.mode==='snapshot'
  const generated=plan.mode==='generated'||snapshot
  const rows=(report?.features||[]).filter(f=>snapshot?f.snapshot:plan.generated?.includes(f.feature))
  const done=rows.length>0 && (snapshot||rows.length===plan.generated?.length) && rows.every(f=>f.complete&&f.current&&f.outcome==='TESTED')
  const limitCount=plan.limits?.length||0
  const unknown=(plan.trace||[]).filter(x=>!x.cases.length).length
  const result=report?.examples
  const matched=result&&result.suite===plan.suite&&result.round===plan.round&&report.round===plan.round&&result.job===report.job
  const observations=new Map(matched?(result.checks||[]).map(x=>[x.id,x.status]):[])
  if(matched)for(const rule of result.verification||[]){
    const states=rule.results.map(x=>x.status)
    observations.set(rule.id,states.includes('VIOLATION')?'VIOLATION':
      states.length&&states.every(x=>['TESTED','VERIFIED'].includes(x))?(states.includes('VERIFIED')?'Verified rule':'TESTED'):'INCONCLUSIVE')
  }
  return <article className="fb-checks fb-procedure">
    <div className="fb-between"><b>Verification procedure</b>
      <Chip tone={generated?'blue':plan.mode==='existing'?'green':'amber'}>{snapshot?'Snapshot':generated?'Private run':plan.mode==='existing'?'Registered':'Partial'}</Chip></div>
    <p>{plan.summary}</p>
    {generated&&<small>The plugin selected a fixed offline runner. Only this revision’s test plan is bound. No permanent permission was added to your project.</small>}
    {generated&&rows.length>0&&<div className="fb-badges">
      <Chip tone={done?'green':'amber'}>Native · {rows.reduce((n,x)=>n+(x.native?.passed||0),0)}/{plan.examples}</Chip>
      <Chip tone={done?'green':'amber'}>Observed · {rows.reduce((n,x)=>n+(x.coverage?.observed||0),0)}/{plan.examples}</Chip>
      <Chip tone={done?'green':'amber'}>{done?'Controls and replay passed':'Check receipts'}</Chip></div>}
    <details open={expanded}><summary>How this is checked</summary>
      <ol>{plan.steps.map((step,i)=><li key={i}>{step}</li>)}</ol>
      <small>Frozen test plan</small><pre>{plan.suite}</pre>
    </details>
    {!!plan.trace?.length&&<details><summary>Request and tests{unknown?' · '+unknown+' without a citation':''}</summary>
      <p>{plan.trace.length-unknown} of {plan.trace.length} parts have a link. A check can cover only part of a sentence. Each status applies to that check on the reviewed revision.</p>
      {plan.trace.map((r,i)=><div key={i} className="fb-case"><b>{r.text}</b>
        {!!r.sharedQuote?.length&&<small>Quoted with other requirements by {r.sharedQuote.join(', ')}. This alone adds no direct evidence.</small>}
        {r.methods?.map((m,k)=><small key={k}>{m.method} · {m.ids.length>3?m.ids.length+' references':m.ids.join(', ')}</small>)}
        <div className="fb-badges">{r.cases.length?r.cases.map(id=>{
          const value=observations.get(id)
          return <Chip key={id} tone={!value?'blue':value==='VIOLATION'?'red':['TESTED','Verified rule'].includes(value)?'green':'amber'}>{id} · {value||'Pending'}</Chip>
        }):<Chip tone="amber">No direct citation</Chip>}</div></div>)}
    </details>}
    {!!limitCount&&<details><summary>Coverage limits · {limitCount}</summary>{plan.limits.map((s,i)=><p key={i}>{s}</p>)}</details>}
    {generated&&<small>{plan.boundary}</small>}
  </article>
}

function FeatureScope({v}){
  const entries=v.features||(v.featureScope?[v.featureScope]:[])
  if(v.kind==='plan')return null
  if(v.sourceOnly)return <small>Source only selected. Runtime tests are off for this project.</small>
  if(!entries.length&&!v.iceSkipped?.length)return <small>{v.procedure?'No active feature binding. Individual results appear separately.':'No reviewed test was bound to this checkout and goal. Start a new private project to generate one.'}</small>
  return <div className="fb-inventory">
    <b>{entries.some(f=>f.generated)?'Generated for this run':v.iceAuto?'Discovered automatically':'Selected test'} · {entries.length} {entries.length===1?'procedure':'procedures'}</b>
    {entries.map(f=><details key={f.id}><summary>{f.id}{f.examples?' · '+f.examples+' examples':''}</summary>
       <p>{f.behavior}</p>
       {f.native===false&&<small>Examples only · no reviewed native test entry</small>}
       {!!f.exclusions?.length&&<p><b>Outside coverage</b><br/>{Array.isArray(f.exclusions)?f.exclusions.join('\n'):String(f.exclusions)}</p>}
    </details>)}
    {!!v.iceSkipped?.length&&<details><summary>Skipped registrations · {v.iceSkipped.length}</summary>
      {v.iceSkipped.map(f=><p key={f.id}>{f.id} · {f.reason}</p>)}</details>}
  </div>
}
const outcomeTone=s=>s==='TESTED'?'green':s==='VIOLATION'?'red':'amber'
function RepairScope({v}){
  if(!v.automaticRepair)return null
  const inPlace=v.inplace&&v.repairs==='auto'
  return <Info icon="Workflow" tone={inPlace?'amber':undefined} title="One automatic correction">
    The builder can ask a fresh worker to correct a reproducible draft failure. The tests stay fixed.
    {inPlace&&<p>If the draft uses no correction, approving this plan also authorizes one in-place repair of a verified Iceblock failure. Independent QA runs again.</p>}
  </Info>
}

function draftStatus(r){
  if(!r)return 'Checking'
  const methods=r.verification?.flatMap(x=>x.results)||[]
  const count=methods.filter(t=>t.status==='VIOLATION').length
  const extra=count?' · rule failed':methods.some(x=>x.status==='INCONCLUSIVE')?' · rule inconclusive':methods.length?' · rules passed':''
  return (methods.length?((r.countLabel||'Examples')+' '):'')+r.passed+' / '+r.total+' passed'+extra
}
function ProofObservations({method:{witness,precision=[]}}){
  // Boundary inputs are safe integers. The answers can lose digits in JSON.parse.
  const match=witness&&precision.find(p=>JSON.stringify(p.args)===JSON.stringify(witness.args))
  const others=precision.filter(p=>p!==match)
  function readout(point){
    const args=point?point.args:witness.args
    const expected=point?point.exact:JSON.stringify(witness.expected)
    const observed=point?point.observed.replace(/^\{"value":(-?\d+)\}$/,'$1'):JSON.stringify(witness.observed?.value??witness.observed)
    return <code key={JSON.stringify(args)}>Input {JSON.stringify(args)}{'\n'}Expected {expected}{'\n'}Observed {observed}</code>
  }
  return <>
    {witness&&<div className="fb-witness"><b>Counterexample</b>{readout(match)}</div>}
    {!!others.length&&<details className="fb-precision" open>
      <summary>{match?'Other exact integer checks':'Exact integer checks'} · {others.length}</summary>
      {others.map(readout)}
    </details>}
  </>
}
function ProofReport({suite,result}){
  if(!suite?.obligations?.length)return null
  const records=Object.fromEntries((result?.verification||[]).map(r=>[r.id,r]))
  return <div className="fb-proofs">
    <div className="fb-between"><b className="fb-inline"><Icon n="ShieldCheck" size={16}/>Properties and proofs</b>
      <small>{suite.obligations.length} {suite.obligations.length===1?'rule':'rules'}</small></div>
    {suite.obligations.map(rule=>{
      const item=records[rule.id]
      return <section key={rule.id} className="fb-proof">
        <small>{rule.file} · {rule.id}</small>
        <b>{rule.label}</b>
        <code>{rule.domain}</code>
        <small>From the request · “{rule.basis}”</small>
        {!!rule.rule_examples?.length&&<details><summary>{rule.rule_examples.length} extra input combinations</summary>
          <small>The rule supplies these expected values. They exercise the implementation and cannot independently confirm the rule.</small>
          <pre>{rule.rule_examples.map(e=>rule.call+'('+e.args.join(', ')+') → '+e.expect).join('\n')}</pre></details>}
        {!item&&<div className="fb-badges">{rule.methods.map(m=><Chip key={m} tone="blue">{m} · {result?'Unknown':'Planned'}</Chip>)}</div>}
        {item?.results.map(m=><div key={m.method} className="fb-method">
          <div className="fb-between"><b>{m.method}</b><Chip tone={m.status==='VERIFIED'?'green':outcomeTone(m.status)}>{m.status}</Chip></div>
          <p>{m.reason}</p>
          <ProofObservations method={m}/>
          {m.model&&<details><summary>Compare the model and rule</summary>
            <pre>{'Model   '+m.model+'\nRule    '+m.reference}</pre>
            <small>The translation and the real code are compared on finite inputs.</small></details>}
          {m.theorems?.map(t=><div className="fb-statement" key={t.name}>
            <code>{t.statement}</code>
            <small>Axioms · {t.axioms.length?t.axioms.join(', '):'none'}</small>
          </div>)}
          {m.source&&<details><summary>See the generated Lean proof</summary><pre>{m.source}</pre></details>}
          {m.inputs?.length>0&&<details><summary>See the {m.inputs.length} inputs</summary><pre>{m.inputs.map(x=>JSON.stringify(x)).join('  ')}</pre></details>}
        </div>)}
        {!!item?.regressions?.length&&<div className="fb-inline"><Icon n="History" size={14}/><small>Earlier counterexamples included · <code>{item.regressions.map(args=>JSON.stringify(args)).join(', ')}</code></small></div>}
        {!!item?.replays?.length&&<details><summary>{item.replays.length} matching runs</summary><pre>{JSON.stringify({source:item.source_sha256,runs:item.replays},null,2)}</pre></details>}
      </section>
    })}
    <small>VERIFIED covers only the named statement and its assumptions. Passing examples cover the inputs shown. The whole project has a separate assessment.</small>
  </div>
}
function ExampleReport({suite,result,ctx,record,details=false,correction,drafts}){
  if(!suite)return null
  const byId=Object.fromEntries((result?.checks||[]).map(r=>[r.id,r]))
  const isFallback=suite.origin==='File checks'
  const failures=result?.failed?.length||0
  const heading=isFallback?'File checks':suite.origin==='Project verification'?'Project verification':'Generated tests'
  const total=suite.cases.length
  return <article className="fb-checks fb-examples">
    <div className="fb-between"><b>{heading}</b>
      <Chip tone={result?outcomeTone(result.outcome):'blue'}>{result?draftStatus(result):total+' planned'}</Chip>
    </div>
    <small>{suite.adapters.join(' · ')} · Plan {suite.round}</small>
    {isFallback&&<Info icon="CircleAlert" tone="amber">No generated behavior test ran. File checks only establish whether selected text is readable or present.</Info>}
    {correction&&<div className={'fb-correct '+(correction.outcome==='Passed'?'good':'')}>
      <div className="fb-between"><b>Draft correction</b><span>{correction.outcome}</span></div>
      {drafts?.length>0&&<div className="fb-trace">{drafts.map((row,i)=><React.Fragment key={row.stage}>{i>0&&<Icon n="ArrowRight" size={14}/>}<span>{draftStatus(row.examples)}</span></React.Fragment>)}</div>}
      <small>{correction.outcome==='Passed'?'The same checks passed on the corrected draft.':correction.outcome==='Unresolved'?'The proposed correction was discarded.':'Verifying one proposed correction.'}</small>
    </div>}
    <ProofReport suite={suite} result={result}/>
    <details open={details||failures>0}>
      <summary>{result?'Expected and observed':'What Iceblock will check'}</summary>
      {suite.cases.map(c=>{
        const hit=byId[c.id]
        return <section className="fb-case" key={c.id}>
          <div className="fb-between"><small>{c.id} · {c.file}</small>{hit&&<Chip tone={outcomeTone(hit.status)}>{hit.status==='TESTED'?'Match':hit.status==='VIOLATION'?'Mismatch':'Unknown'}</Chip>}</div>
          <b>{c.label}</b>
          <p>Expected <code>{JSON.stringify(c.expect)}</code></p>
          {hit&&<p>Observed <code>{hit.observed??'Unavailable'}</code></p>}
          {hit&&hit.status!=='TESTED'&&<small>{hit.reason}</small>}
          {hit?.loaded&&<details>
            <summary>Browser loaded {hit.loaded.count} {hit.loaded.count===1?'file':'files'}{hit.loaded.targets!=null?' · '+hit.loaded.targets+' in edit scope':''}</summary>
            <pre>{hit.loaded.paths.join('\n')}{hit.loaded.count>hit.loaded.paths.length?'\n…':''}</pre>
            <small>Both runs requested these files. This does not show which lines ran.</small>
          </details>}
          {!isFallback&&<small>From the request · “{c.basis}”</small>}
        </section>
      })}
    </details>
    {suite.profile&&<details><summary>How Iceblock chose the checks</summary>
      <p>{suite.profile.indexed.toLocaleString()} indexed sources · {suite.profile.focus.toLocaleString()} in focus · {suite.profile.excluded.toLocaleString()} entries excluded</p>
      <p>File types · {Object.entries(suite.profile.extensions).map(([ext,n])=>ext+' × '+n).join(', ')}</p>
      {!!suite.profile.surfaces?.length&&<p>Possible checks · {suite.profile.surfaces.join(' · ')}</p>}
      {!!suite.profile.browser_pages?.length&&<p>Pages to consider · {suite.profile.browser_pages.join(', ')}{suite.profile.page_count>suite.profile.browser_pages.length?' …':''}</p>}
      {!!suite.profile.verification?.length&&<div><b>Which tools could apply?</b>
        {suite.profile.verification.map(x=><p key={x}>{x}</p>)}
        <small>See the measurements above for what ran. A missing tool or unsupported rule leaves a gap.</small></div>}
      <p>The designer can read the selected files, the request and the planned interface. Each generated behavior case quotes the part it checks.</p>
      {suite.profile.test_paths>0&&<p>{suite.profile.test_paths} potential test paths · {suite.profile.registered} reviewed procedures in scope</p>}
      {!!suite.profile.possible_tests.length&&<pre>{suite.profile.possible_tests.join('\n')}</pre>}
      <small>Filenames help with discovery. A project test requires its own approval before it can run.</small>
    </details>}
    {!!suite.limits.length&&<details><summary>Coverage gaps · {suite.limits.length}</summary>
      {suite.limits.map((s,i)=><p key={i}>{s}</p>)}</details>}
    {!isFallback&&suite.origin!=='Project verification'&&<small>Each supported example runs twice with controls. Passing examples cover only the inputs shown.</small>}
    {ctx&&<details><summary>Test files and receipts</summary>
      <PathBox path={suite.path} label="Reveal frozen tests" ctx={ctx}/>
      <small>Test digest · <code>{suite.sha256}</code></small>
      {record&&<PathBox path={record} label="Reveal example results" ctx={ctx}/>}
      {result&&<pre>{JSON.stringify({run:result.run,subject:result.subject,controls:result.controls},null,2)}</pre>}
    </details>}
  </article>
}
function suiteFor(v,round){
  return round===v.round?v.testSuite:v.plans.find(p=>p.round===round)?.testSuite
}

function SourceReport({source}){
  if(!source)return null
  const c=source.coverage||{}
  return <article className="fb-checks">
    <div className="fb-between"><b>Iceblock · source</b><Chip tone={outcomeTone(source.outcome)}>{source.outcome}</Chip></div>
    {!!c.required&&<div className="fb-measures">
      <span><b>{c.observed}/{c.required}</b><small>Probes run</small></span>
      <span><b>{(c.files||0).toLocaleString()}</b><small>Files read</small></span>
      <span><b>{c.replays||0}</b><small>Replays</small></span>
    </div>}
    {source.controls&&<small>Known-good and faulty controls · {source.controls}</small>}
    {source.probes?.map(p=><div key={p.id} className={'fb-probe '+(p.result==='pass'?'green':'red')}>
      <Icon n={p.result==='pass'?'CircleCheck':'CircleX'}/><span>{p.label}</span></div>)}
    {source.witnesses?.map(w=><Info key={w.id} tone="red" icon="CircleX" title={'Reproduced · '+w.id}>
      {w.details?.map((t,i)=><p key={i}>{t}</p>)}</Info>)}
    {!c.required&&<p>{source.reason}</p>}
    <details><summary>Scope and evidence</summary>
      {source.exclusions?.map((s,i)=><p key={i}>{s}</p>)}
      <pre>{JSON.stringify({claim:source.claim_sha256,manifest:source.artifacts,coverage:c,attempts:source.attempts},null,2)}</pre>
    </details>
  </article>
}
function RuntimeReport({features}){
  if(!features?.length)return null
  return <div className="fb-inventory">{features.map(f=><article className="fb-checks" key={f.run||f.feature}>
    <div className="fb-between"><b>{f.snapshot?'Snapshot · ':''}{f.feature}</b><Chip tone={outcomeTone(f.outcome)}>{f.outcome}</Chip></div>
    {f.native?.outcome&&<p>Native tests · {f.native.outcome}{f.native.passed!=null?' · '+f.native.passed+' passed':''}</p>}
    {f.native?.reason&&<p>{f.native.reason}</p>}
    {f.coverage?.required>0&&<p>Behavior · {f.coverage.observed}/{f.coverage.required} observed · {f.coverage.replays} replays<br/>Controls · {f.controls||'pending'}</p>}
    {f.finite&&<p>Reviewed examples · {f.finite.outcome}{f.finite.examples?' · '+f.finite.examples+' cases':''}</p>}
    {f.reason&&<p>{f.reason}</p>}
    {f.witness&&<Info tone="red" icon="CircleX" title="Reproduced failure"><pre>{JSON.stringify(f.witness,null,2)}</pre></Info>}
    <details><summary>Open runtime receipt</summary><pre>{JSON.stringify(f,null,2)}</pre></details>
  </article>)}</div>
}
function Report({v,index=-1,ctx,condensed=false}){
  const report=v.reports.at(index)
  if(!report)return <div className="fb-pad"><p>{v.kind==='qa'?'The report will appear when the independent reviewer finishes.':v.kind==='diagnose'?'Open the source check for details. The diagnosis appears on the run map.':v.kind==='plan'?'This run reviews only the plan.':'Independent QA will appear after the build.'}</p></div>
  const result=report.outcome, native=result.claims?.['public-output']?.native
  return <div className="fb-pad">
    <div className="fb-badges"><Chip icon={native==='pass'?'CircleCheck':'CircleX'} tone={native==='pass'?'green':'red'}>Source · {native}</Chip>
    <Chip tone={outcomeTone(result.outcome)} icon="ShieldCheck">Feature · {result.outcome}</Chip>
    <Chip tone={result.overall==='failed'?'red':report.incomplete||result.overall!=='clean'?'amber':'green'}>{result.overall==='failed'?'Review failed':report.incomplete||result.overall!=='clean'?'Review open':'Checks complete'}</Chip></div>
    {result.outcome==='UNTESTED'&&<Info tone="amber" icon="CircleAlert" title="Why the feature is open">
      {report.procedure?.summary||result.reason||'No matching current Iceblock receipt was available.'}
      {!report.procedure&&<p>Earlier records keep their original verdict. A new private run can create a procedure for supported examples.</p>}
    </Info>}
    {!condensed&&<Procedure plan={report.procedure} report={report}/>}
    {condensed&&report.examples?<div className="fb-badges"><Chip tone={outcomeTone(report.examples.outcome)}>
      {report.examples.countLabel==='File checks'?'File checks':'Independent examples'} · {report.examples.passed}/{report.examples.total} passed</Chip>{report.examples.verification?.length>0&&
        <Chip tone={outcomeTone(report.examples.outcome)}>Rules · {report.examples.verification.flatMap(x=>x.results).filter(t=>['VERIFIED','TESTED'].includes(t.status)).length}/{report.examples.verification.flatMap(x=>x.results).length} passed</Chip>}<Chip tone={outcomeTone(report.examples.outcome)}>{report.examples.outcome}</Chip></div>:
      <ExampleReport suite={suiteFor(v,report.round)} result={report.examples} ctx={ctx}
       record={v.proof.find(r=>r.job===report.job)?.examplesRecord}
       correction={report.round===v.round?v.correction:null} drafts={v.trialDrafts}/>}
    <SourceReport source={report.source}/>
    <ProjectChecks rows={report.projectChecks}/>
    <RuntimeReport features={report.features}/>
    {!report.features?.length&&!report.projectChecks?.length&&<FeatureScope v={v}/>}
    {report.inspected&&<small>Files opened by Reviewer B · {report.inspected.opened}/{report.inspected.indexed}<br/>Complete diffs delivered · {report.inspected.reviewed}/{report.inspected.changes}</small>}
    {result.reason&&!report.source&&<p>{result.reason}</p>}
    {result.witness&&!report.features?.length&&<Info tone="red" icon="TriangleAlert" title="Reproduced failure"><pre>{JSON.stringify(result.witness,null,2)}</pre></Info>}
    {['specification','standards'].map(key=><div key={key} className="fb-reading">
      <b>{titleCase(key)}</b><p>{report[key].summary}</p>
      {report[key].violations.map((s,i)=><Info tone="red" key={i} icon="CircleX">{s}</Info>)}
      {report[key].suggestions.map((s,i)=><p key={i}><strong>Suggestion</strong> · {s}</p>)}
    </div>)}
    <div className="fb-reading"><b>What remains open</b>{report.limits.map((s,i)=><p key={i}>{s}</p>)}</div>
    {report.candidate&&<small>Candidate <code>{report.candidate.slice(0,16)}</code></small>}
    {report.feature&&!report.features?.length&&<details><summary>Iceblock receipt</summary><pre>{JSON.stringify(report.feature,null,2)}</pre></details>}
  </div>
}


function Evidence({v,ctx}){
  const [which,pick]=useState('latest')
  const [filter,find]=useState(''), [maxDiff,showDiffs]=useState(12)
  const changes=v.diff.filter(d=>d.name.toLowerCase().includes(filter.toLowerCase()))
  const [mode,switchMode]=useState('checks')
  const index=which==='latest'?-1:Number(which)
  const report=v.reports.at(index)
  return <div className="fb-grid">
   <div className="fb-column">
    <Block title="Evidence" icon="ClipboardCheck" end={<div className="fb-segment">
      {['checks','diff','plans'].map(name=><button key={name} aria-pressed={name===mode} onClick={()=>switchMode(name)}>{titleCase(name)}</button>)}</div>}>
      {mode==='checks'&&<div className="fb-pad">
        <Setup v={v}/>
        <Procedure plan={v.procedure} report={v.reports.at(-1)?.round===v.round?v.reports.at(-1):null}/>
        {v.check&&<p>{v.check}</p>}
        <ExampleReport suite={v.testSuite} result={v.proof.filter(p=>p.round===v.round).at(-1)?.examples}
           record={v.proof.filter(p=>p.round===v.round).at(-1)?.examplesRecord}
           ctx={ctx} correction={v.correction} drafts={v.trialDrafts} details={true}/>
        {!!v.trialDrafts?.length&&<details><summary>Before applying edits · {v.trialDrafts.length} {v.trialDrafts.length===1?'draft':'drafts'}</summary>
          {v.trialDrafts.map(r=><div key={r.stage}><h3>{titleCase(r.stage)}</h3>
            <ExampleReport suite={v.testSuite} result={r.examples} ctx={ctx} record={r.examplesRecord}/>
            <SourceReport source={r.source}/><ProjectChecks rows={r.projectChecks}/></div>)}</details>}
        {!v.proof.length&&<Info icon="Hourglass">Measurements start with the approved baseline or the first direct review.</Info>}
        {v.proof.map((row,i)=><details key={row.job+row.stage}>
          <summary><span className="fb-inline"><Icon n={['pass','TESTED'].includes(row.result)?'CircleCheck':'CircleX'}/>{titleCase(row.role)} · {row.stage}</span>
              <Chip tone={row.result==='pass'?'green':row.result==='fail'?'red':outcomeTone(row.result)}>{titleCase(row.result)}</Chip></summary>
          <p>Plan {row.round} · {row.worker||row.job.slice(0,10)}</p>
          <pre>{row.detail}</pre>
          <ExampleReport suite={suiteFor(v,row.round)} result={row.examples} ctx={ctx} record={row.examplesRecord}/>
          <SourceReport source={row.source}/>
          <ProjectChecks rows={row.projectChecks}/>
          {row.projectRecord&&<PathBox path={row.projectRecord} label="Reveal test receipt" ctx={ctx}/>}
          <RuntimeReport features={row.features}/>
          {row.sourceRecord&&<PathBox path={row.sourceRecord} label="Reveal source report" ctx={ctx}/>}
          {row.sourceSeal&&<small>Report digest · <code>{row.sourceSeal}</code></small>}
          {Object.entries(row.artifact).map(([k,d])=><p key={k}>{k}<br/><code>{d}</code></p>)}
          {row.record&&<PathBox path={row.record} label="Reveal receipt" ctx={ctx}/>}
        </details>)}
        <small>Checks are shown in the order they ran. Each receipt is tied to the named file versions.</small>
      </div>}
      {mode==='diff'&&<div className="fb-pad">{!v.diff.length&&<p>No file changes recorded for this revision.</p>}
        {v.diff.length>12&&<input type="search" placeholder="Filter changed paths" onChange={e=>{find(e.target.value);showDiffs(12)}} value={filter}/>}
        {changes.slice(0,maxDiff).map(d=><div className="fb-diff" key={d.name}><b>{d.name}</b>
          <pre>{d.diff.split('\n').map((line,i)=><span className={line.startsWith('+')?'green':line.startsWith('-')?'red':line.startsWith('@@')?'blue':''} key={i}>{line||' '}</span>)}</pre>
          {d.partial&&<small>Preview only · {d.chars.toLocaleString()} characters in the full diff. Review the actual files before accepting.</small>}
          {d.completePatch&&<PathBox path={d.completePatch} label="Reveal full diff" ctx={ctx}/>}
          <small>Before · {d.old.slice(0,12)}<br/>After · {d.new.slice(0,12)}</small></div>)}
        {changes.length>maxDiff&&<Button kind="wide" onClick={()=>showDiffs(maxDiff+12)}>More changes · {maxDiff} of {changes.length}</Button>}
        <PathBox ctx={ctx} path={v.exported||v.project}/>
      </div>}
      {mode==='plans'&&<div className="fb-pad">{!v.plans.length&&<p>The first design review is still pending.</p>}
        {[...v.plans].reverse().map((p,i)=><article key={i}>
          <b>Plan {p.round} · {p.blocked?'Revision needed':'Reviewed'}</b>
          <p>{p.goal}</p><p>{p.plan}</p>
          <Info title="Reviewer A" icon="ScanSearch">{p.challenge}<p>{p.counterexample}</p></Info>
          <ExampleReport suite={p.testSuite} ctx={ctx}/>
          <p>{p.check}</p><small>{p.revision?.slice(0,16)}</small></article>)}
      </div>}
    </Block>
   </div>
   <Block title="QA reports" icon="Microscope" end={v.reports.length>1&&<select aria-label="Review version" value={which} onChange={e=>pick(e.target.value)}>
     <option value="latest">Latest</option>{v.reports.map((r,i)=><option key={r.job} value={i}>#{i+1} · Plan {r.round}</option>)}</select>}>
     {report&&(report!==v.reports.at(-1)||report.round!==v.round||!v.result||report.candidate!==v.candidate)&&<div className="fb-pad"><Info tone="amber">Historical review. It cannot authorize a new decision.</Info></div>}
     <Report v={v} index={index} ctx={ctx} condensed={mode==='checks'&&report===v.reports.at(-1)&&report?.round===v.round}/>
   </Block>
  </div>
}
function Decision({v,data,choose,send,control,locked,ctx,open,setNew}){
  const phase=v.phase
  const [nextGuide,setNextGuide]=useState('')
  useEffect(()=>{setNextGuide('')},[v.code])
  const active=v.running&&v.job
  const names=phase==='setup'&&Date.now()>=v.setupRequest?.expires?['refresh-setup','skip']:v.choices.filter(x=>x!=='stop')
  const isPlan=phase==='approval'||phase==='objection'
  const isReview=['decision','findings'].includes(phase)&&v.result
  const state=phase==='closed'?v.outcome:active?'Live worker':v.running?'Checking handoff':data.archived?'Project record':'Your decision'
  return <Block title={state} icon={active?'Activity':phase==='closed'?'Archive':'UserRoundCheck'}
    end={v.code&&!v.running&&phase!=='closed'?<code>{v.code}</code>:null} extra="fb-decision">
    {v.running&&!active?<div className="fb-pad">Waiting for the coordinator to confirm the next step…</div>:active&&!data.archived?<Live key={v.job} {...{v,data,control,locked}}/>:<>
     <div className="fb-pad">
       {phase==='setup'&&<Setup v={v} permission/>}
       {v.attention&&<Info tone="amber" title="Needs attention" icon="CircleAlert">{v.attention}</Info>}
       {phase==='hold'&&v.draftCheck&&<SourceReport source={v.draftCheck}/>}
       {isPlan&&<>
         <Setup v={v}/>
         <h3>{phase==='objection'?'Revise the plan':v.designTree?'Use this project layout?':v.kind==='plan'?'Keep this plan?':'Allow the build?'}</h3>
         <p>{v.plan}</p>
         {v.answer&&<p>{v.answer}</p>}
         <Info icon="ScanSearch" title="Reviewer A">{v.challenge}<p>{v.counterexample}</p></Info>
         <b>{v.designTree?'Proposed paths':v.kind==='plan'?'Files in scope':'Files the builder can change'}</b><Files v={v}/>
         {v.inplace&&<Info tone="amber" icon="ShieldAlert" title="Existing checkout"><code>{v.project}</code>{v.kind==='change'&&<p>Approval allows edits in this folder.</p>}</Info>}
         <b>Automatic checks</b><p>{v.check}</p>
         <Procedure plan={v.procedure}/>
         <ExampleReport suite={v.testSuite} ctx={ctx}/>
         <RepairScope v={v}/>
         <FeatureScope v={v}/>
         {v.alternative&&<Info tone="amber">{v.alternative.reason}</Info>}
         <small>{v.limits}</small>
       </>}
       {phase==='question'&&<><h3>The planner needs one detail</h3><p>{v.question}</p></>}
       {phase==='owner-build'&&<><h3>Ready for your changes</h3><Files v={v}/><PathBox path={v.project} ctx={ctx}/><p>When your changes are complete, submit them here for fresh QA.</p></>}
       {v.paused&&<><h3>Continue to the next worker?</h3><p>{labels[phase]} is next. Nothing will start until you continue.</p>
         {!data.archived&&<label>Guidance for this handoff only<textarea rows={3} maxLength={1200} value={nextGuide} onChange={e=>setNextGuide(e.target.value)} placeholder="Optional note before the next worker starts…"/></label>}</>}
       {phase==='findings'&&<Info icon="Search" title="Diagnosis">{v.diagnosis}</Info>}
       {phase==='findings'&&v.kind==='diagnose'&&<><ExampleReport suite={v.testSuite} result={v.proof.at(-1)?.examples} ctx={ctx}/><SourceReport source={v.proof.at(-1)?.source}/><ProjectChecks rows={v.proof.at(-1)?.projectChecks}/><RuntimeReport features={v.proof.at(-1)?.features}/></>}
       {isReview&&<Setup v={v}/>}
       {isReview&&<h3>{v.result.overall==='failed'?'Review the failures':v.result.overall==='clean'&&!v.reports.at(-1)?.incomplete?'Review the results':'Review the gaps'}</h3>}
       {phase==='closed'&&<>
         {v.exported&&<PathBox path={v.exported} ctx={ctx}/>}
         {v.kind==='plan'&&v.plan&&<p>{v.plan}</p>}
         {v.result&&<p>Iceblock · {v.result.outcome}<br/>{v.result.reason}</p>}
         {v.diff.length>0&&<Button icon="GitCompare" onClick={()=>open('evidence')}>Review evidence</Button>}
         <small>Project history stays here. No release was started.</small>
         {!data.archived&&<Button icon="Plus" kind="primary wide" onClick={()=>setNew(true)}>New project</Button>}
       </>}
     </div>
     {isReview&&<Report v={v} ctx={ctx}/>}
     {!data.archived&&!!names.length&&<div className="fb-pad fb-actions">
       {names.map((action,i)=><Button key={action} kind={'wide '+(!i?'primary':'')} icon={actions[action]?.[0]}
        disabled={locked} onClick={()=>action==='continue'&&nextGuide.trim()?send('Frostbolt: continue '+v.code+' '+nextGuide.trim()):choose(action)}>{actions[action]?.[1]||action}</Button>)}
       <small className="fb-inline"><Icon n="LockKeyhole" size={13}/>Only this revision. Release stays separate.</small>
     </div>}
    </>}
  </Block>
}
function Confirm({action,v,close,send,locked,control}){
  const [text,setText]=useState(action==='revise'?v.goal:'')
  const [ok,setOk]=useState(false)
  const needText=['answer','revise','diagnose'].includes(action)
  const warning=['accept-gaps','repair'].includes(action)||v.inplace&&action==='approve'
  const heading=actions[action]?.[1]||action
  const info={approve:'Authorize this plan and one independent review. The builder will be limited to the files below.',
    stop:v.running?'Ask Hermes to stop the active worker. The result will be held until Hermes confirms that it stopped.':'Close this project and preserve all existing files and receipts. This does not undo previous edits.',
    'accept-gaps':'This records your acceptance of the current findings and missing coverage. It does not run more tests.',
    accept:'Record the decision for this candidate. Nothing will be published.',
    repair:'This authorizes a single repair of the named witness and one independent retest.',
    'use-tree':'Create a private working folder with these paths and start planning the build. The builder waits for your separate approval.',
    'owner-build':'Frostbolt will record the baseline, then wait for you to edit the named files yourself.',
    'reconcile-qa':'Only use this after the recorded evidence has been restored. A fresh reviewer will recheck the candidate.',
    retest:'Start a new independent review of the same candidate. No editing is allowed.',
    recover:'Check the original worker and recover only a confirmed boundary. No work will be replayed.',
    revise:'Replace the complete objective. Earlier permission is withdrawn. Keep the files and original boundaries unchanged.',
    diagnose:'Specify what to investigate. This grants no permission to fix anything.',
    answer:v.question}
  function confirm(){
    const suffix=needText?' '+text.trim():action==='repair'?' '+v.witness:''
    if(action==='stop'&&v.running)control('stop')
    else send('Frostbolt: '+action+' '+v.code+suffix)
    close()
  }
  return <div className="fb-shade" onKeyDown={e=>{if(e.key==='Escape')close()}}>
    <section role="dialog" aria-modal="true" aria-label={heading} className="fb-dialog fb-pad">
      <div className="fb-between"><h3>{heading}</h3><Button kind="icon" icon="X" aria-label="Dismiss" onClick={close}/></div>
      <p>{info[action]}</p>
      {action==='approve'&&<><RepairScope v={v}/><ExampleReport suite={v.testSuite}/></>}
      {['approve','owner-build','use-tree'].includes(action)&&<><p>{v.plan}</p><Files v={v}/><code>{v.project}</code></>}
      {action==='repair'&&<pre>{JSON.stringify(v.result.claims?.[v.repairClaim]?.iceblock?.witness||v.result.witness||v.witness,null,2)}</pre>}
      {action==='accept-gaps'&&<>
       <Info tone="amber" icon="ShieldAlert" title={'Iceblock · '+v.result.outcome}>{v.result.reason||v.result.overall}
        {v.result.violations?.map((line,i)=><p key={i}>{line}</p>)}
        {v.reports.at(-1)?.limits.map((line,i)=><p key={i}>{line}</p>)}</Info>
       {v.candidate&&<small>Candidate {v.candidate.slice(0,16)}</small>}</>}
      {needText&&<textarea autoFocus placeholder={action==='diagnose'?'What needs investigation?':action==='answer'?'Your answer':'Revised objective'} value={text} maxLength={1500} rows={5} onChange={e=>setText(e.target.value)}/>}
      {warning&&<label className="fb-inline"><input type="checkbox" checked={ok} onChange={e=>setOk(e.target.checked)}/>
       {action==='accept-gaps'?'I accept these findings and coverage gaps.':action==='repair'?'I approve exactly one repair.':v.repairs==='auto'&&v.automaticRepair?'I authorize these edits and one draft or verified in-place repair.':'I authorize edits to these existing files.'}</label>}
      <div className="fb-buttons"><Button autoFocus={!needText} onClick={close}>Cancel</Button><Button kind={action==='stop'?'danger':'primary'} onClick={confirm}
       disabled={locked||warning&&!ok||needText&&!text.trim()}>{action==='stop'&&v.running?'Stop worker':heading}</Button></div>
    </section>
  </div>
}


function Settings({v,control,send,locked,ctx,limit}){
  const [copied,setCopied]=useState(false)
  const eligible=!v.running&&['question','decision','findings','objection','approval','research','design'].includes(v.phase)
  function mode(m){
    if(m===v.mode)return
    if(v.running)control(m)
    else send('Frostbolt: '+m+' '+v.code)
  }
  return <Block title="Handoffs" icon="SlidersHorizontal"><div className="fb-pad">
    <p>Frostbolt runs only when you start a project or give the next direction in this chat.</p>
    <Setup v={v}/>
    {['auto','manual'].map(m=><button key={m} className="fb-option" disabled={locked||v.phase==='closed'||v.phase==='setup'} aria-pressed={v.mode===m} onClick={()=>mode(m)}>
      <Icon n={v.mode===m?'CircleCheck':'Circle'} size={17}/><span><b>{m==='auto'?'Automatic handoffs':'Manual handoffs'}</b>
      <p>{m==='auto'?'Move to each allowed worker until a decision, blocker or limit.':'Pause before every new worker. Continue from this pane.'}</p></span></button>)}
    <Info title={v.autopilot?'Private Autopilot':'Your decisions'} icon="ShieldCheck">{v.autopilot?'The first request lets a reviewed private plan proceed. Pausing, revising or moving chats restores manual plan approval.':'A new plan needs approval before edits.'} Independent QA waits for you to accept, revise or stop. Release is separate.</Info>
    <b>Scope and access</b><Files v={v} all/><p>{v.inplace?'This project uses the original folder.':'This project uses a private local workspace.'}</p>
    <p>Each worker can search the index and open focused file pages. Only the builder can propose changes to plan targets. Iceblock discovers existing approvals and reports gaps in coverage.</p>
    <small>One active worker{Number.isInteger(limit)&&limit>0?` · up to ${limit} minutes each`:""} · no unattended retries</small>
    {eligible&&<details><summary>Continue in a fresh chat</summary>
       <p>Optional. You can stay here. A handoff moves this project and its evidence to a fresh local Hermes chat. No worker starts during the move.</p>
       {v.handoff?<><p>Paste this one line into your new chat. Your original decision code expires after the move.</p><pre>Frostbolt: {v.handoff}</pre>
         <Button icon="Copy" disabled={locked} onClick={async()=>{try{setCopied(!!(await ctx.os.writeClipboard('Frostbolt: '+v.handoff)))}catch{setCopied(false)}}}>{copied?'Copied':'Copy continuation'}</Button></>:
         <Button icon="MessagesSquare" disabled={locked} onClick={()=>send('Frostbolt: handoff '+v.code)}>Prepare continuation</Button>}
    </details>}
  </div></Block>
}

const tabs=[['map','Workflow','Run map'],['evidence','ClipboardCheck','Evidence'],['activity','History','Activity'],['automation','SlidersHorizontal','Automation']]
let lastOpened=null
const localOwner=(conn,owner)=>(conn==null||conn==='local')&&owner?.connectionId==='local'
const chatScope=(conn,profile,owner)=>JSON.stringify([conn||'local',profile,owner?.connectionId,owner?.profile])
function here(scope,sid){
  const st=host.state, owner=st.focusedSessionOwner.get(), conn=st.connectionId.get(), profile=st.profile.get()
  return localOwner(conn,owner)&&owner.profile==='default'&&profile==='default'&&
     (st.focusedStoredSessionId.get()||'')===sid&&chatScope(conn,profile,owner)===scope
}
function Shell({ctx,compact}){
  const stored=useValue(host.state.focusedStoredSessionId)
  const profile=useValue(host.state.profile)
  const conn=useValue(host.state.connectionId)
  const owner=useValue(host.state.focusedSessionOwner)
  const busy=useValue(host.state.busy)
  const scope=chatScope(conn,profile,owner)
  const local=localOwner(conn,owner)
  const supported=local&&profile==='default'&&owner.profile==='default'
  // A route switch can return Desktop to another agent. Keep the pane mounted
  // on the original chat and expand it into the native dialog top layer.
  const frame=useRef(null)
  const [wide,resize]=useState(false)
  function expandView(){
    const node=frame.current
    if(!node||node.matches(':modal'))return
    try{node.close();node.showModal();resize(true)}
    catch{if(!node.open)node.show();host.notify({kind:'info',message:'Expand the right pane using its divider.'})}
  }
  function shrink(){
    const node=frame.current
    if(node?.matches(':modal')){node.close();node.show()}
    resize(false)
  }
  useEffect(()=>{shrink()},[scope,stored])
  const sid=stored||''
  const canResume=lastOpened?.conn===(conn||'local')&&!!lastOpened?.id
  const startHere=supported&&(compact||sid&&(!canResume||lastOpened.id===sid))
  const body=<div className={'fb-root '+(compact&&!wide?'fb-side':'fb-full')}>
    <style>{styles}</style>
    {startHere?<Workspace key={scope+':'+sid} {...{ctx,profile,busy,local,scope,expandView,sid}} compact={compact&&!wide}
        collapse={wide?shrink:null} remember={()=>{if(sid)lastOpened={conn:conn||'local',id:sid}}}/>:
      <div className="fb-body"><div className="fb-inner"><div className="fb-start">
        <div className="fb-welcome"><span className="fb-brand"><Icon n="mark" size={25}/>Frostbolt</span>
          <h2>One chat per project</h2><p>Start with the default local Hermes agent. Open the Frostbolt tab beside the conversation to watch and steer the work.</p></div>
        {local?<Block><div className="fb-pad">
          {canResume&&<Button icon="MessagesSquare" kind="primary wide" onClick={()=>localOwner(host.state.connectionId.get(),host.state.focusedSessionOwner.get())&&host.openSession(lastOpened.id,{profile:'default',awaitHydration:true}).catch(()=>host.notify({kind:'info',message:'Open your original project conversation in Chats.'}))}>Return to project chat</Button>}
          <Button icon="Plus" kind={'wide '+(canResume?'':'primary')} onClick={()=>localOwner(host.state.connectionId.get(),host.state.focusedSessionOwner.get())&&host.newChat('default')}>New Hermes chat</Button>
          <small>Your current conversation stays intact. This only opens a chat.</small>
        </div></Block>:<Info title={owner?'Switch to a local connection':'Choose a local conversation'}>Frostbolt waits until Hermes can confirm this chat belongs to a local agent.</Info>}
      </div></div></div>}
  </div>
  return compact?<dialog className="fb-pane-frame" aria-label="Frostbolt workspace" ref={frame} open onCancel={e=>{e.preventDefault();shrink()}}>{body}</dialog>:body
}
function Workspace({ctx,compact,profile,busy,local,scope,expandView,sid,collapse,remember}){
  const [data,show]=useState(blank),[tab,open]=useState('map'),[selected,select]=useState(null)
  const [archive,browse]=useState(''),[dialog,ask]=useState(null),[fresh,setNew]=useState(false)
  const [failure,fail]=useState(''),[offline,setOffline]=useState(false),[fallback,copy]=useState('')
  const [sending,setSending]=useState(false),[ready,setReady]=useState(false),[cycle,refresh]=useState(0)
  const sendingRef=useRef(false), root=useRef(null), mounted=useRef(true)
  const v=data.run, current=v&&!fresh, job=v?.job, code=v?.code
  const locked=offline||!ready||sending||data.archived||!local
  const chatLocked=locked||busy
  const match=()=>here(scope,sid)
  const refreshSoon=()=>refresh(r=>r+1)
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false}},[])
  useEffect(()=>{
    let gone=false, timer
    const run=async()=>{
      if(gone||!match()||!local)return
      let delay=busy?650:2300
      try{
        const result=await ctx.rest('/state?session='+encodeURIComponent(sid||'')+(archive?'&run='+encodeURIComponent(archive):''))
        if(gone||!match())return
        if(!result?.version||result.session!==(sid||''))throw new Error('Unexpected profile response')
        if(result.run?.running)delay=680
        if(result.run&&!result.archived)remember()
        show(result)
        setReady(true)
        setOffline(false)
        if(result.run?.phase!=='closed')setNew(false)
      }catch(e){if(!gone){setOffline(true);delay=4200}}
      if(!gone)timer=setTimeout(run,delay)
    }
    run()
    return()=>{gone=true;clearTimeout(timer)}
  },[ctx,cycle,sid,archive,scope,local,busy])
  useEffect(()=>{select(null);ask(null)},[v?.round,job,code,archive])
  useEffect(()=>{if(root.current)root.current.scrollTop=0},[tab,archive,v?.id,fresh,data.testPreview?.id])
  async function goChat(){
    if(!match())return
    if(collapse)collapse()
    if(sid)await host.openSession(sid,{profile:profile||'default',awaitHydration:true})
    else await host.newChat(profile||'default')
  }
  async function send(text){
    if(sendingRef.current||chatLocked||!match()||host.state.busy.get())return
    sendingRef.current=true;setSending(true);fail('');copy('')
    try{
      const id=sid||'new'
      if(!host.composer.submit(id,text)){
        await goChat()
        let sent=false
        for(let i=0;i<14;i++){
          await new Promise(r=>setTimeout(r,110))
          const focused=host.state.focusedStoredSessionId.get()
          if(!match()||host.state.busy.get()||(focused||'')!==(sid||''))break
          if(host.composer.submit(id,text)){sent=true;break}
        }
        if(!sent){
          if(mounted.current)copy(text)
          else host.notify({kind:'info',message:'Use the Frostbolt pane beside the active chat to send this decision.'})
        }
      }
    }catch{if(mounted.current)copy(text)}
    finally{
      setTimeout(()=>{sendingRef.current=false;if(mounted.current){setSending(false);refreshSoon()}},1100)
    }
  }
  async function control(op,message=''){
    if(locked||!job||!match()||sendingRef.current)return false
    sendingRef.current=true;setSending(true);fail('')
    try{
      await ctx.rest('/control',{method:'POST',body:{session:sid,run:v.id,job,op,message}})
      return true
    }catch{fail('The worker changed or the control was unavailable. Refresh and check Activity before retrying.');return false}
    finally{sendingRef.current=false;setSending(false);refreshSoon()}
  }
  function choose(action){
    if(['continue','export','accept-plan','submit','allow','allow-host','allow-packages','skip','refresh-setup'].includes(action))send('Frostbolt: '+action+' '+v.code)
    else ask({action,code,job})
  }
  const statusTone=v?.attention?'red':v?.running?'blue':v?.phase==='closed'?'green':'amber'
  return <>
    <div className="fb-top">
      <span className="fb-brand"><Icon n="mark" size={23}/>Frostbolt</span>
      {v&&!compact&&<small> / &nbsp; FB-{v.id.slice(0,6).toUpperCase()}</small>}
      <div className="fb-tools">
        {data.history.length>1&&<label className="fb-history" title="Project history"><Icon n="Archive"/><select aria-label="Project history" value={archive} onChange={e=>{browse(e.target.value);show(blank);setReady(false);setNew(false);open('map')}}>
          {data.history.map((h,i)=><option key={h.id} value={i?h.id:''}>{i?'Past · ':'Current · '}{wrap(h.goal,44)}</option>)}</select></label>}
        <Button icon="RefreshCw" kind="icon" title="Refresh status" aria-label="Refresh status" onClick={()=>{fail('');refreshSoon()}}/>
        {compact?<Button icon="Maximize2" kind="icon" title="Expand workspace" aria-label="Expand workspace" onClick={expandView}/>:<Button icon="MessagesSquare" onClick={collapse||goChat}>{sid||collapse?'Back to chat':'New chat'}</Button>}
      </div>
    </div>
    <div className="fb-body" ref={root}>
     <div className="fb-inner">
      {!local?<Info tone="amber" title="Open a local chat">Frostbolt is installed for the local Hermes profile only.</Info>:
       offline?<Info tone="amber" title="Frostbolt cannot reach the local plugin">Use your default local profile and enable Frostbolt in Plugins. Reopen Hermes after installation if the connection is still unavailable.<Button onClick={refreshSoon}>Retry</Button></Info>:
       !ready?<p className="fb-pad">Connecting to this conversation…</p>:<>
        {failure&&<Info tone="red" icon="CircleAlert">{failure}</Info>}
        {fallback&&<Info tone="amber" title="Use the open chat"><pre>{fallback}</pre><Button icon="Copy" onClick={()=>ctx.os.writeClipboard(fallback)}>Copy command</Button></Info>}
        {!!data.testPreview&&(!v||v.phase==='closed')&&!data.archived&&<TestPreview key={data.testPreview.id} item={data.testPreview} locked={chatLocked} {...{send,ctx}}/>}
        {!current?<Empty preview={data.testPreview} {...{send,compact,sid,ctx}} locked={chatLocked} back={fresh?()=>setNew(false):null}/>:
        <>
         <div className="fb-title">
           <div><h2 title={v.goal}>{compact?wrap(v.goal,84):wrap(v.goal,140)}</h2>
           <div className="fb-badges"><Chip tone={statusTone} icon={v.running?'Activity':v.phase==='closed'?'Check':'CircleDot'}>
              {v.paused?'Paused':v.interrupted?'Interrupted':labels[v.phase]||titleCase(v.phase)}</Chip>
             <small>Plan {v.round} · {v.mode==='auto'?(v.autopilot?'Private Autopilot':'Auto'):'Manual'}</small></div></div>
           {!data.archived&&(v.choices.includes('stop')||v.running&&job)&&<Button icon="Square" kind="stop" disabled={v.running?locked:chatLocked} onClick={()=>choose('stop')}>{compact?'Stop':'Stop run'}</Button>}
         </div>
         {data.archived&&<Info title="Read-only history">Decisions apply only to the current project.<Button kind="text" onClick={()=>{browse('');show(blank);setReady(false)}}>Return to current</Button></Info>}
         <nav aria-label="Frostbolt views">{tabs.map(([id,icon,name])=><button key={id} title={name} aria-label={name} aria-pressed={tab===id} onClick={()=>open(id)}>
          <Icon n={icon}/><span>{name}</span></button>)}</nav>
         {tab==='map'&&<div className="fb-grid fb-workflow">
           <div className="fb-column">
             <StepMap v={v} select={select} selected={selected}/>
             <div className="fb-recent"><Feed data={data} short open={()=>open('activity')}/></div>
           </div>
           <Decision {...{v,data,choose,send,control,ctx,open,setNew}} locked={v.running?locked:chatLocked}/>
         </div>}
         {tab==='activity'&&<Feed data={data}/>}
         {tab==='evidence'&&<Evidence v={v} ctx={ctx}/>}
         {tab==='automation'&&<Settings {...{v,control,send,ctx}} limit={data.workerLimitMinutes} locked={v.running?locked:chatLocked}/>}
        </>}
      </>}
     </div>
    </div>
    <div className="fb-bottom"><span className={'fb-inline '+(ready&&!offline?'online':'')}><i/>{offline?'Disconnected':sending?'Sending…':ready?'Local · '+(profile||'default'):'Connecting'}</span>
      <span className="fb-inline"><Icon n="LockKeyhole" size={12}/>Release held</span></div>
    {dialog&&dialog.job===job&&dialog.code===code&&<Confirm v={v} key={dialog.action} action={dialog.action} close={()=>ask(null)}
        send={send} control={control} locked={v.running?locked:chatLocked}/>}
  </>
}
export default {
  id:'frostbolt',name:'Frostbolt',
  register(ctx){
    ctx.registerMany([
      {id:'pane',area:'panes',title:'Frostbolt',data:{placement:'right',width:'362px',collapsible:true},render:()=> <Shell ctx={ctx} compact={true}/>},
      {id:'workspace',area:'routes',data:{path:'/frostbolt'},render:()=> <Shell ctx={ctx} compact={false}/>},
      {id:'nav',area:'sidebar.nav',data:{path:'/frostbolt',label:'Frostbolt',codicon:'zap'}}
    ])
  }
}
