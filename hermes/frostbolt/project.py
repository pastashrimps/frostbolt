"""Bound project paths, independent checks, review material and explicit export."""
from __future__ import annotations
import difflib
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
from . import measure, workspace
from .workspace import MAX_FILE, DENY, legal
from .kit import BASE, sha
from .store import require, encode, directory, Refused

TEMPLATES={"web":["index.html"], "site":["index.html","styles.css","app.js"],
           "lean":["Proof.lean"],"python":["main.py"],"javascript":["main.js"],"typescript":["main.ts"],"document":["README.md"],"json":["data.json"],"project":["README.md"]}
CHECK="contract"
CLAIM="public-output"
CHECKER=BASE/"measure.py"

def write(path, data):
    with path.open("xb") as f:
        f.write(data if type(data) is bytes else str(data).encode("utf-8"))
    path.chmod(0o600)
    return str(path)

def save(path,data):
    return write(path,encode(data))

def verify_root(root):
    require(root.is_absolute() and root.resolve()==root and root.is_dir() and root.stat().st_uid==os.getuid(),
            "Choose an existing, owned folder by its full canonical path, without links.")
    require(not any((p/".git").exists() for p in root.parents),
            "This folder is inside another checkout. Choose the exact checkout root.")
    require(not (root/".git").is_symlink(),"Linked Git metadata is unsupported.")

def read(root,names):
    return {name:workspace.text(root,name) for name in names}

def digests(files):
    return dict(files.stamps) if isinstance(files,workspace.Sources) else {name:sha(text.encode()) for name,text in files.items()}

def infer(goal):
    if re.search(r"\b(python|\.py|python3)\b",goal,re.I): return "python"
    if re.search(r"\b(type|java)script\b",goal,re.I) and re.search(r"\b(function|utility|module|helpers?)\b",goal,re.I) and not re.search(r"\b(website|web|html|page|browser|app)\b",goal,re.I):
        return "typescript" if re.search(r"\btypescript\b",goal,re.I) else "javascript"
    if re.search(r"\b(json)\b",goal,re.I): return "json"
    if re.search(r"\b(?:lean ?4?|\.lean)\b",goal,re.I) and re.search(r"\b(theorem|prove|proof|lemma)\b",goal,re.I):return "lean"
    if re.search(r"\b(guide|manual|memo|readme|markdown|article|report|documentation|story|draft|essay)\b",goal,re.I): return "document"
    return "web"

def parse_start(text):
    # Options are parsed only at the start of an explicit message. File or tool output cannot call this.
    lines=text.strip().splitlines()
    header=lines.pop(0).strip() if lines else ""
    m=re.fullmatch(r"(?i)(start|new|plan|change|qa|diagnose|guided|autopilot)(?:\s+(.*))?",header)
    op=m[1].lower() if m else "start"
    kind=op if op in {"plan","qa","diagnose"} else "change"
    header=(m[2] or "") if m else header
    form=None
    if m and header.split(" ",1)[0].lower() in TEMPLATES:
        form,_,header=header.partition(" ")
        form=form.lower()
    options={}
    more=[]
    for line in lines:
        option=re.fullmatch(r"(?i)(workspace|copy from|files|add|feature|handoffs|expect each|expect|testing|repairs)\s*:\s*(.+)",line.strip())
        if option:
            k=option[1].lower()
            require(k not in options,"Specify each project option only once.")
            options[k]=option[2].strip()
        else:
            more.append(line)
    goal="\n".join([header,*more]).strip()
    require(1<=len(goal)<=1600 and "\0" not in goal,"Describe one objective in up to 1,600 characters.")
    require(not ("workspace" in options and "copy from" in options),"Choose a private copy or an existing workspace.")
    existing=options.get("workspace") or options.get("copy from")
    require(not options.get("feature") or (options.get("workspace") and kind!="plan"),
            "A feature must be approved for the exact existing workspace in this Hermes kit.")
    require(kind!="qa" or existing, "Direct QA needs an existing project folder.")
    selected=options.get("files")
    full=bool(existing and (not selected or selected in ("*",".")))
    form="files" if existing else ("project" if selected else form or infer(goal))
    names=[] if full else ([legal(v.strip(),existing=bool(existing)) for v in selected.split(",")] if selected else list(TEMPLATES[form]))
    workspace.unique(names)
    tree=bool(not existing and not selected and form=="project" and kind=="change")
    if tree:
        kind="plan"
        names=["PROJECT-OUTLINE.md"]
    added=[legal(v.strip()) for v in options["add"].split(",")] if options.get("add") else []
    require(not added or ("copy from" in options and kind=="change"),"Use Add only with a private project copy.")
    require(not ("expect" in options and "expect each" in options),"Choose Expect or Expect each, once.")
    each="expect each" in options
    markers=[s.strip() for s in options.get("expect each",options.get("expect","")).split("|") if s.strip()]
    require(not each or markers,"Add the required text for each target.")
    require(len(markers)<=32 and sum(map(len,markers))<=900 and all(len(s)<=100 for s in markers),"Use up to 32 expected phrases of 100 characters each, 900 in total.")
    testing=options.get("testing","auto").lower()
    require(testing in ("auto","source") and not (testing=="source" and options.get("feature")),
            "Choose Testing auto or source. Feature requires automatic runtime checks.")
    mode=options.get("handoffs","auto").lower()
    require(mode in ("manual","auto"),"Choose auto or manual handoffs.")
    pilot=op=="autopilot"
    repairs=options.get("repairs","draft").lower()
    require(repairs in ("auto","draft","manual"),"Repairs accepts auto, draft or manual.")
    require(not pilot or ("workspace" not in options and mode=="auto" and testing=="auto"),
            "Autopilot is for a private copy or a new project with automatic testing. Use start for original files or manual handoffs.")
    require(repairs!="auto" or (testing=="auto" and (kind=="change" or tree) and mode=="auto"),
            "Automatic repair needs an editable project, automatic testing and automatic handoffs.")
    return dict(goal=goal,form=form,files=names,kind=kind,existing=existing,tree=tree,each=each,
          pilot=pilot,repairs=repairs,
          full=full,add=added,testing=testing,inplace="workspace" in options,feature=options.get("feature"),markers=markers,
          unclear=op=="guided",manual=mode=="manual")

def owned_folder(root,existing):
    folder=Path(existing).expanduser()
    home=Path.home().resolve()
    require(folder.is_absolute() and folder.is_relative_to(home) and len(folder.relative_to(home).parts)>=2
            and all(not p.startswith(".") and p.casefold() not in DENY and p!=".." for p in folder.relative_to(home).parts)
            and folder.resolve()==folder and folder.is_dir() and folder.stat().st_uid==os.getuid()
            and not folder.is_relative_to(root) and not root.is_relative_to(folder),
            "Choose an owned project folder inside your home, outside hidden or system folders.")
    workspace.exact_names(home,[str(folder.relative_to(home))])
    return folder

def create(root,run,options):
    base=directory(root/"runs"/run)
    require(base.resolve()==base,"The project path must be local and unlinked.")
    scratch=directory(base/"receipts")
    evidence=directory(base/"review")
    existing=options.get("existing")
    names=options["files"]
    inplace=options["inplace"]
    media={}
    excluded={}
    added=options.get("add",[])
    if existing:
        original=owned_folder(root,existing)
        if inplace:
            verify_root(original)
        if options.get("full"):
            names,media,excluded=workspace.discover(original)
        else:
            workspace.exact_names(original,names)
        require(names,"No supported text files were found. Check the folder and its ignore rules.")
        require(all(not os.path.lexists(original/n) for n in added),"Add can only name brand-new files. Choose a different path.")
        workspace.unique([*names,*media,*added])
        stamps=workspace.fingerprint(original,names)
    else:
        stamps={n:sha(b"") for n in names}
    source=original if inplace else directory(base/"project")
    files=[*names,*added]
    if not inplace:
        for name in files:
            directory((source/name).parent)
            if existing and name in stamps:
                write(source/name,workspace.text(original,name,stamps[name]))
                if (original/name).stat().st_mode & stat.S_IXUSR:(source/name).chmod(0o700)
            else:
                # Iceblock fingerprints tracked inputs before the build. A single
                # newline is a blank editable file, never a passing baseline.
                initial="\n" if options.get("compileProcedure") else ""
                write(source/name,initial)
                stamps[name]=sha(initial.encode())
        for name,digest in media.items():
            directory((source/name).parent)
            asset=workspace.raw(original,name,asset=True)
            require(sha(asset)==digest,"A media asset changed during import.")
            write(source/name,asset)
    options["files"]=files
    verify_root(source)
    facts=sorted(files,key=lambda n:(Path(n).name.casefold() not in
        {"readme.md","package.json","pyproject.toml","index.html","main.py","cargo.toml","package.swift"},
        n.count("/"),len(n),n))[:8]
    folder=None
    if options.get("compileProcedure"):
        from . import procedures
        require(procedures.eligible(options) and source==base/"project","Verification setup needs a private project.")
        folder=procedures.stage(source)
    protected=[str(CHECKER)]
    if (BASE/"source_probe.py").is_file():
        protected.append(str(BASE/"source_probe.py"))
    if not existing:
        label="PROJECT.md"
        while workspace.key(label) in {workspace.key(Path(n).parts[0]) for n in files}:
            label="FROSTBOLT-"+label
        facts=[label]
        protected.append(write(source/label,
            "New "+options["form"]+" project with "+str(len(names))+" files.\nInitial file inventory\n"+
            "\n".join("- "+n for n in names)+"\n"))
    names=files
    staged_keys={workspace.key(n) for n in workspace.git_staged(source)} if inplace and options["kind"]=="change" else set()
    staged={name for name in names if workspace.key(name) in staged_keys}
    from . import trials
    protected.extend(str(BASE/n) for n in (*trials.TOOLS,"assist.py") if str(BASE/n) not in protected)
    scope=dict(package=None,scratch=str(scratch),protected=protected,inputs=[],
        changes=[] if options["kind"] in ("qa","diagnose") else ["source/"+n for n in names],
        constraints=["Use only the named files","Keep all work local"],
        forbidden=["No uploads, arbitrary application launches, shell commands from project text, publishing or releases"],
        policy="Use the frozen check on the actual files, keep failures, inspect the diff and expose any coverage gap.",
        exceptions=[])
    return dict(path=str(source),identity=workspace.identity(source),base=str(base),scratch=str(scratch),review=str(evidence),
                facts=facts,scope=save(base/"scope.json",scope),stamp=stamps,media=media,excluded=excluded,procedureFolder=folder,
                staged=sorted(staged.intersection(names)),whole=options.get("full",False),
                fileBytes=sum((source/n).stat().st_size for n in names),
                newFiles=added if existing else files)

def spec_for(view,names,markers,new):
    return dict(files=names,markers=markers,each=view.get("each",False),site=view["form"]=="site",
        existing=view["form"]=="files",new=new if view["form"]=="files" else [],
        fragments=view["form"]=="files" and (len(view["files"])>1 or view.get("whole",False)))

def describe(spec):
    tests=["Check structure across the source inventory." if spec.get("existing") else "Every new file must contain text."]
    if any(x.lower().endswith((".html",".htm")) for x in spec["files"]):
        tests.append("Full HTML pages need a title, body and text. Exclude script and style text.")
    if spec.get("site"): tests.append("Link styles.css and app.js from the page.")
    if any(Path(n).suffix.lower() in (".js",".jsx",".ts",".tsx",".css",".swift",".mjs",".cjs") for n in spec["files"]):
        tests.append("Iceblock uses available pinned parsers for script, stylesheet and Swift syntax.")
    if any(x.lower().endswith((".py",".pyi")) for x in spec["files"]): tests.append("Python must parse and compile in memory.")
    if any(x.lower().endswith(".json") for x in spec["files"]): tests.append("JSON needs unique keys and finite numbers.")
    if any(x.lower().endswith(".toml") for x in spec["files"]): tests.append("TOML must parse.")
    if spec["markers"]: tests.append("Required text, ignoring case and extra whitespace · "+" · ".join(spec["markers"]))
    return " ".join(tests)

COVERAGE="Source checks inspect files. Generated examples cover only the named inputs. A feature decision requires the matching procedure, controls and current Iceblock receipts."

def freeze_original(state,files):
    # SQLite retains only identities and paths. A before-image remains available for
    # every reviewer, owner submission and repair even for a large workspace.
    where=directory(Path(state["review"])/("before-"+secrets.token_hex(8)))
    for name,code in files.items():
        directory((where/name).parent)
        write(where/name,code)
    state.update(beforeRoot=str(where),beforeStamp=digests(files))
    state.pop("before",None)

def original(state):
    if state.get("beforeRoot"):
        return workspace.Sources(state["beforeRoot"],state["beforeStamp"])
    return state["before"]

def groups(names,state):
    # Split by actual serialized receipt budget. The pinned CLI takes at most
    # 4 MiB for any one input record, independent of the number of project files.
    batch=[]
    size=0
    for name in names:
        cost=len(os.fsencode(state["scratch"]))+160+len(name.encode())*2
        if batch and size+cost>2_800_000:
            yield batch
            batch=[]
            size=0
        batch.append(name)
        size+=cost
    if batch:yield batch

def expand_targets(targets,names,eligible):
    """Resolve a plan against the frozen index, never against a changing directory."""
    require(type(targets) is list and targets and all(type(n) is str and n for n in targets)
            and len(set(targets))==len(targets),"The planner needs a nonempty list of distinct edit targets.")
    known=set(names)
    allowed=set(eligible)
    selected={}
    patterns=[]
    for entry in targets:
        if entry in known:matches=[entry]
        else:
            require("*" in entry and len(entry)<=512 and not entry.startswith(("/",".","~"))
                 and ".." not in entry.split("/") and not set("?[]\\")&set(entry) and entry.isprintable(),
                 "The proposed edit list included an unavailable path. Revise the plan.")
            matches=[n for n in names if Path(n).full_match(entry,case_sensitive=True)]
            require(matches,"A proposed file pattern has no matches in the project index.")
            patterns.append(entry)
        require(set(matches)<=allowed,
                "The proposed edit list included a staged or protected path. Revise the plan.")
        selected.update(dict.fromkeys(matches))
    return list(selected),patterns

def integer_terms(goal, suite, new, browser=False):
    """Carry verified large-integer constraints into a new private plan before review."""
    from . import contracts, requirements
    rules=suite.get("obligations") or []
    if len(rules)!=2 or not all(r.get("precision_examples") and r.get("file") in new for r in rules):
        return ""
    # Only derive a commitment from the same validated, matching, unrestricted
    # pair that qualified for actual examples. Never copy model prose or answers.
    fresh=[{k:v for k,v in r.items() if k!="precision_examples"} for r in rules]
    requirements.precision_plan(goal,new,[r for r in suite["cases"] if not r.get("derived")],fresh)
    if not all(r.get("precision_examples") for r in fresh):
        return ""
    for actual,expected in zip(rules,fresh):
        require(contracts.precision_inputs(actual)==contracts.precision_inputs(expected),
                "The two precision contracts no longer agree. Review the plan again.")
    note=("Required integer precision. Preserve exact Python and JavaScript integer results even when a total exceeds "
          "Number.MAX_SAFE_INTEGER. Use BigInt or equivalent exact arithmetic before the first lossy operation. "
          "Accept the specified integer arguments and return an integer, using BigInt for unsafe JavaScript results. "
          "Compare both functions on the frozen boundary inputs.")
    displayed=any(r.get("derived") and r.get("kind")=="web" and r.get("check",[""])[0]=="text"
                  and r.get("expect")==fresh[0]["precision_examples"][0]["exact"] for r in suite["cases"])
    if browser and displayed:
        note+=(" For the matching calculator, preserve integer digits from input through display. Call the shared "
               "function and display the exact decimal result without converting it back to Number. "
               "Handle zero for both Number and BigInt.")
    return note


def propose(view,state,plan,markers,targets=None,designer=None):
    names=view["files"]
    eligible=state.get("editable",names)
    selected=list(eligible)
    if view.get("whole") and view["kind"]=="change":
        require(targets,"A whole-project plan needs a specific edit list. Revise with the intended paths.")
    view["patterns"]=[]
    if targets is not None:
        selected,view["patterns"]=expand_targets(targets,names,eligible)
    if view["kind"]!="change":selected=[]
    new=state.get("newFiles",[])
    if view["kind"]=="change":
        require(set(new)<=set(selected),"The plan must account for all requested new files.")
    view["targets"]=selected
    if designer and view["kind"]=="change":
        amended=designer(selected)
        if amended is not None:
            require(type(amended) is str and 0<len(amended)<=1600,"Unconfirmed draft correction.")
            plan=amended
    if new and view.get("testSuite") and not view["inplace"]:
        from . import trials
        interface=trials.browser_terms(view["testSuite"],new)
        precision=integer_terms(view["goal"],view["testSuite"],new,bool(interface))
        if precision:plan+="\n\n"+precision
        if interface:plan+="\n\n"+interface
    existing=snapshot(view,state)
    dest=directory(Path(state["review"])/secrets.token_hex(8))
    focus=selected or names
    focus_set=set(focus)
    spec=spec_for(view,names,markers,new)
    spec["focus"]=focus
    check=describe(spec)
    if view.get("each") and markers:check+=" Every edit target must match separately." if selected else " Every selected file must match separately."
    elif selected and len(selected)<len(names) and markers:check+=" Look for required text only in the edit targets."
    claims=[]
    checks=[]
    meta=[]
    def add(key,claim,paths,terms,behavior,feature=None,aux=False):
        sample=spec_for(view,paths,terms,new)
        if terms:sample["focus"]=[n for n in paths if n in focus_set]
        if key!=CHECK:sample["site"]=False
        alternative=None
        if not aux and view["kind"]=="change":
            before=measure.result(sample,(existing[n] for n in paths))
            if before=="PASS":
                alternative=dict(check=key,stage="build",kind="already-passes",
                    reason="The original files already satisfy this source check. Preserve that result.",
                    method="Repeat the check and have a fresh reviewer inspect the actual diff against the goal.")
        specpath=save(dest/(key+".json"),sample)
        specsha=sha(Path(specpath).read_bytes())
        proc=dict(executable=str(Path(sys.executable).resolve()),
            arguments=["-IB",str(CHECKER),"--manifest",specpath,specsha,"@entry"],stdin=None)
        procpath=save(dest/(key+"-procedure.json"),proc)
        if not aux:
            claims.append(dict(id=claim,behavior=behavior,feature=feature,
                positive="Meet the approved requirements and inspect the requested public behavior.",
                negative="Missing required text, invalid checked structure or a violated reviewed example must be visible.",
                expectation=expected,alternative=alternative))
        checks.append(dict(id=key,claim=claim,category="lint" if aux else "behavior",required=True,
             method="external",target="source/"+paths[0],dependencies=["source/"+n for n in paths[1:]],procedure=procpath))
        meta.append(dict(key=key,files=paths,argv=[proc["executable"],*proc["arguments"][:-1]]))
        return alternative
    expected=write(dest/"expected.txt","PASS\n")
    set_selected=set(selected)
    ordered=selected+[n for n in names if n not in set_selected]
    # Keep the coordinator's authorized repair target inside the behavior scope.
    if view.get("procedure",{}).get("mode")=="generated":
        covered=set(state["bindings"][0]["sources"])
        ordered.sort(key=lambda n:(n not in set_selected,n not in covered))
    batches=list(groups(ordered,state))
    # Global phrases can occur in any batch. Iceblock verifies the full frozen manifest
    # independently and injects any failure in the review. Never restrict them to batch 1.
    aggregate=bool(markers and not view.get("each") and not set(focus)<=set(batches[0]))
    if aggregate:check+=" Iceblock checks required text across batches. Each batch checks structure independently."
    for i,batch in enumerate(batches):
        if i==0:
            alternative=add(CHECK,CLAIM,batch,[] if aggregate else markers,state.get("binding",{}).get("behavior") or check,view["feature"])
        else:
            add("structure-"+str(i),CLAIM,batch,markers if view.get("each") else [],"",aux=True)
    for entry in state.get("bindings",[]):
        if entry["claim"]==CLAIM:continue
        allowed=set(entry["sources"])
        covered=[n for n in ordered if n in allowed] or [ordered[0]]
        add(entry["claim"],entry["claim"],covered,[],entry["behavior"],entry["id"])
    scope_text=("Edit only · "+", ".join(selected)) if selected else "Inspect only"
    details="\n\n".join([view["goal"],plan,scope_text,
        "Expanded against the reviewed index · "+encode(view["patterns"]) if view.get("patterns") else "","Reviewed sources · "+", ".join(names),check,
        "Iceblock · "+encode(view.get("features",[])),
        "Verification procedure · "+state["procedureSeal"] if state.get("procedureSeal") else "",
        ("Generated tests · "+state["suite"]["sha256"] if state.get("suite") else ""),
        ("Private correction budget · 1" if view.get("automaticRepair") else "No automatic draft correction"),
        "Proposed private file tree · "+encode(view["tree"]) if view.get("tree") else "",
        alternative["reason"] if alternative else "Keep the original observation.",COVERAGE])
    doc=write(dest/"plan.md",details)
    path=save(dest/"proposal.json",dict(plan=doc,claims=claims,checks=checks,new_tests={}))
    freeze_original(state,existing)
    state.update(proposal=path,spec=spec,stamp=digests(existing),measurements=meta,
                 planDoc=doc,planDigest=sha(details.encode()),approvedTargets=selected)
    view.update(plan=plan,check=check,markers=markers,alternative=alternative,limits=COVERAGE,
        checkTargets={c["claim"]:c["target"][7:] for c in checks if c["category"]=="behavior"})
    return path

def validate_tree(paths):
    require(type(paths) is list and paths and all(type(n) is str and "," not in n for n in paths),
        "The Planner needs to return a nonempty list of exact new relative file paths. Revise the project request.")
    for n in paths:legal(n)
    workspace.unique(paths)
    return paths

def snapshot(view,state,unchanged=True):
    root=Path(state["path"])
    verify_root(root)
    require(not state.get("identity") or state["identity"]==workspace.identity(root),
            "The reviewed project folder was replaced. Start a fresh review.")
    stamps=workspace.fingerprint(root,view["files"])
    if unchanged:
        require(stamps==state["stamp"],"A selected file changed outside this handoff. Review the change and revise the plan.")
    workspace.assets(root,state.get("media",{}))
    return workspace.Sources(root,stamps)

def observation(engine,view,state,job,role,stage):
    data=snapshot(view,state,unchanged=role!="owner" or stage=="baseline")
    mappings=state.get("measurements") or [dict(key=CHECK,files=view["files"])]
    entries=[]
    for check in mappings:
        key=check["key"]
        folder=Path(state["scratch"])/(job+"-"+stage+("-"+key if key!=CHECK else ""))
        folder.mkdir(mode=0o700)
        captured=[write(folder/("entry" if i==0 else "dependency-"+str(i-1)),data[n])
            for i,n in enumerate(check["files"])]
        argv=([*check["argv"],captured[0]] if "argv" in check else
            [str(Path(sys.executable).resolve()),"-IB",str(CHECKER),encode(state["spec"]),*captured])
        result=subprocess.run(argv,input=b"",cwd=folder,env=engine.env,capture_output=True,timeout=100)
        require(result.returncode==0,"The fixed measurement could not finish. No pass was recorded.")
        rec=dict(assignment=job,stage=stage,check=key,argv=argv,cwd=str(folder),exit=result.returncode,loaded=captured,
                 stdout=write(folder/"out",result.stdout),stderr=write(folder/"err",result.stderr))
        path=save(folder/"execution.json",rec)
        row=engine.call("observe","--stage",stage,"--check",key,"--record",path)
        require(row.get("result") in ("fail","pass"),"The observation did not match the reviewed files.")
        entries.append(dict(id=key,record=path,result=row["result"],detail=result.stdout.decode().strip()[:250]))
    stamps=digests(data)
    worst=next((it for it in entries if it["result"]=="fail"),entries[0])
    item=dict(job=job,role=role,stage=stage,result=worst["result"],detail=worst["detail"],
        artifact=stamps if len(stamps)<=40 else {"Source manifest":sha(encode(stamps).encode())},
        count=len(stamps),record=entries[0]["record"],checks=entries,round=view["round"],
        subject=row.get("subject"),worker=row.get("reviewer"))
    view["proof"].append(item)
    if role=="owner" and stage=="candidate":
        state["stamp"]=stamps
    return item

def patch_for(name,old,text):
    # Preserve complete before and after files. A large summary is paged independently.
    left,right=old.splitlines(),text.splitlines()
    # Avoid quadratic alignment and giant misleading diffs on generated files
    # with a long repeated prefix or suffix. Keep original line numbers.
    start=0
    size=min(len(left),len(right))
    while start<size and left[start]==right[start]:start+=1
    end=0
    while end<size-start and left[-1-end]==right[-1-end]:end+=1
    skip=max(0,start-3)
    tail=max(0,end-3)
    parts=difflib.unified_diff(left[skip:len(left)-tail],right[skip:len(right)-tail],
        fromfile="a/"+name,tofile="b/"+name,n=3,lineterm="")
    def adjust(m):
        return "@@ -"+str(int(m[1])+skip)+m[2]+" +"+str(int(m[3])+skip)
    patch="\n".join(re.sub(r"^@@ -(\d+)(,\d+|) \+(\d+)",adjust,line) if skip and line.startswith("@@ ") else line
                     for line in parts)
    return patch or "Line ending or final newline changed."

def differences(state,files):
    before=original(state)
    result=[]
    budget=130_000
    for name in files:
        if (isinstance(files,workspace.Sources) and isinstance(before,workspace.Sources)
                and before.stamps[name]==files.stamps[name]):continue
        old=before[name]
        text=files[name]
        if text!=old:
            patch=patch_for(name,old,text)
            limit=max(0,min(24_000,budget))
            preview=patch[:limit]
            budget-=len(preview)
            result.append(dict(name=name,diff=preview,chars=len(patch),partial=len(preview)<len(patch),
                                old=sha(old.encode()),new=sha(text.encode())))
    return result

def eligible(view,state,names):
    require(view["kind"]=="change" and set(names)<=set(state.get("approvedTargets",view["files"]))
        and {"source/"+n for n in names}<=set(state.get("write_scope",[])),
        "The proposed change exceeded this assignment's approved paths. Nothing was replaced.")

def apply(view,state,files,job,engine,worker):
    require(files and set(files)<=set(view["files"]) and all(type(v) is str and "\0" not in v
                 and len(v.encode())<=MAX_FILE and not workspace.SENSITIVE.search(v.encode())
                 for v in files.values()),
            "The builder must return approved UTF-8 files without credentials, up to 4 MiB per file.")
    root=Path(state["path"])
    current=snapshot(view,state)
    delta=differences({"before":current},files)
    require(delta,"The builder returned no change. No files were replaced.")
    names=[item["name"] for item in delta]
    eligible(view,state,names)
    require(all(workspace.recognized(n,files[n].encode()) for n in names),
            "An extensionless draft lost its source header. No files were replaced.")
    require(all(files[n].strip() for n in names),"An edit would empty a file. No files were replaced.")
    require(any(p["job"]==job and p["stage"]=="baseline" and (
                p["checks"][0]["result"]=="fail" or view["alternative"] or view["phase"]=="repair") for p in view["proof"]),
            "The reviewed baseline is missing or has no approved exception.")
    if view["inplace"]:
        require(not {workspace.key(n) for n in workspace.git_staged(root)}.intersection(workspace.key(n) for n in names),
                "A target is staged in Git. Use a private copy to avoid mixing edits.")
        check=measure.result({**state["spec"],"files":names,"markers":[]},(files[n] for n in names))
        require(check=="PASS","The proposed files failed the structural check before an in-place edit. No files were replaced.")
        # Check the draft as inert data before the first write to a real checkout.
        # Only changed files are tested here. Full QA runs against the final checkout.
        if state.get("planDoc"):
            from . import source_probe
            stage=directory(Path(state["base"])/"preflight"/job)
            for n in names:
                directory((stage/n).parent)
                write(stage/n,files[n])
            report=source_probe.run(engine.data/"kit",stage,names,[],{n:sha(files[n].encode()) for n in names},
                state["planDoc"],reference_sha256=state["planDigest"],timeout=110)
            view["draftCheck"]=report
            if report["outcome"] not in ("TESTED","UNTESTED"):
                reason=next((t for w in report.get("witnesses",[]) for t in w.get("details",[])),report["reason"])
                raise Refused("In-place draft held by Iceblock. "+reason+" No files were replaced.")
    original={n:current[n] for n in names}
    backup=directory(Path(state["base"])/"originals"/job)
    save(backup/"before.json",original)
    # Keep a private snapshot and atomically replace each changed regular file. Never follow links.
    staged=[]
    try:
        for change in delta:
            name=change["name"]
            path=root/name
            require(digests(read(root,[name]))[name]==state["stamp"][name],"A target changed. Start a new review.")
            require(backup.stat().st_dev==path.parent.stat().st_dev,
                    "Choose a private copy for a checkout on another volume.")
            fd,tmp=tempfile.mkstemp(prefix=".frostbolt-",dir=backup)
            staged.append((name,Path(tmp)))
            with os.fdopen(fd,"wb") as f:
                os.fchmod(f.fileno(),stat.S_IMODE(path.stat().st_mode)&0o777)
                f.write(files[name].encode())
                f.flush()
                os.fsync(f.fileno())
        engine.before_edit(job,worker)
        # Staging outside the checkout keeps every input comparable to its approved snapshot.
        published=[]
        try:
            for name,tmp in staged:
                require(digests(read(root,[name]))[name]==state["stamp"][name],"A target changed before replacement.")
                tmp.replace(root/name)
                published.append(name)
        except Exception:
            for name in reversed(published):
                # Revert only bytes this handoff wrote, and never clobber an intervening edit.
                if read(root,[name])[name]==files[name]:
                    temp=Path(write(backup/(secrets.token_hex(8)+".restore"),original[name]))
                    temp.chmod(stat.S_IMODE((root/name).stat().st_mode)&0o777)
                    temp.replace(root/name)
            raise
    finally:
        for _,tmp in staged:
            tmp.unlink(missing_ok=True)
    state["stamp"].update(digests({name:files[name] for name in names}))
    snapshot(view,state)
    view["diff"]=delta

def build_report(view,state,job):
    files=snapshot(view,state)
    delta=differences(state,files)
    changes=["source/"+d["name"] for d in delta]
    require(changes,"No changed files were observed.")
    require(set(changes)<={"source/"+n for n in state.get("approvedTargets",view["files"])},"Owner changes exceeded the reviewed plan.")
    if any(item.get("partial") for item in delta):
        patches=directory(Path(state["review"])/("patches-"+job))
        before=original(state)
        for index,item in enumerate(delta):
            if item.get("partial"):
                name=item["name"]
                item["completePatch"]=write(patches/(str(index+1)+".diff"),patch_for(name,before[name],files[name]))
    view["diff"]=delta
    return save(Path(state["scratch"])/(job+"-build.json"),
        dict(assignment=job,changes=changes,explanations={n:"Implement the approved plan for this path."
              for n in changes},limits=[COVERAGE],skips={}))

def export(view,state):
    files=snapshot(view,state)
    if view["inplace"]:
        return state["path"]
    home=Path.home().resolve()
    folder=home/"Frostbolt Projects"
    require(folder.resolve()==folder,"Choose an unlinked Frostbolt Projects folder.")
    folder.mkdir(exist_ok=True,mode=0o700)
    require(folder.is_dir() and folder.stat().st_uid==os.getuid(),"The export folder is not owned by this account.")
    slug=re.sub("[^a-zA-Z0-9]+","-",view["goal"])[:46].strip("-").lower() or "project"
    out=folder/(slug+"-"+view["id"][:8])
    if out.exists():
        require(out.resolve()==out and workspace.fingerprint(out,view["files"])==state["stamp"],
                "A different export already exists. The accepted copy is still in the private project folder.")
        workspace.assets(out,state.get("media",{}))
        return str(out)
    temp=Path(tempfile.mkdtemp(dir=folder,prefix=".frostbolt-"))
    try:
        for name,code in files.items():
            directory((temp/name).parent)
            write(temp/name,code)
            if (Path(state["path"])/name).stat().st_mode & stat.S_IXUSR:(temp/name).chmod(0o700)
        for name in state.get("media",{}):
            directory((temp/name).parent)
            write(temp/name,workspace.raw(Path(state["path"]),name,asset=True))
        workspace.assets(temp,state.get("media",{}))
        require(workspace.fingerprint(temp,view["files"])==state["stamp"],"The saved copy did not match the reviewed files.")
        require(not os.path.lexists(out),"A destination appeared. No file was replaced.")
        temp.rename(out)
    finally:
        if temp.exists():
            shutil.rmtree(temp)
    return str(out)
