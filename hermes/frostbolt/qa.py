"""Find exact-checkout Iceblock bindings, freeze procedure inputs, retain independent receipts."""
from __future__ import annotations
import json
import subprocess
from pathlib import Path
import re
from . import project, workspace, proof_tools
from .kit import sha
from .store import checkfile, require, Refused, encode

def document(path):
    require(path.resolve()==path and checkfile(path).is_file(),"Missing or linked Iceblock registration.")
    try:
        return json.loads(path.read_bytes())
    except (ValueError,OSError):
        raise Refused("Unreadable Iceblock registration. No new approval was created.") from None

def check_tools(env):
    try:proof_tools.verify_environment(env)
    except (OSError,ValueError,subprocess.SubprocessError):
        raise Refused("A reviewed verification tool changed. Inspect the approved procedure again.") from None

def inspect(core,binding):
    root=(core.kit/"iceblock").resolve(strict=True)
    pid=binding["project"]
    feature=binding["feature"]
    require(re.fullmatch("[a-f0-9]{64}",pid) and re.fullmatch("[a-z0-9][a-z0-9-]{0,62}",feature),
            "Invalid Iceblock registration.")
    folder=root/"procedures"/pid/feature
    fixed=set()
    approval=None
    if binding.get("native"):
        approval=document(folder/"current.json").get("approval")
        require(type(approval) is str and re.fullmatch("[a-f0-9]{64}",approval),"Invalid procedure review pointer.")
        inputs=document(folder/"reviews"/(approval+".json"))["inputs"]
        check_tools(inputs["native"]["env"])
        authorized=inputs["native"]["env"].get("FROSTBOLT_CHECKOUT_ID")
        require(authorized is None or authorized==workspace.identity(core.source),
                "The directory for this Iceblock approval was replaced. Review the new checkout.")
        fixed.update(inputs["files"])
    elif binding.get("checked"):
        approval=document(root/"approvals"/pid/"index.json")["features"][feature]["review"]
    sources=[]
    if binding.get("checked"):
        raw=document(root/"profiles"/pid/feature/"claim.json")
        require(raw["behavior"]==binding.get("behavior"),"The approved behavior changed during discovery.")
        fixed.update(raw["requirement"]["references"])
        sources=raw["sources"]
    require(binding==core.ice("scope",feature),"Iceblock registration changed during discovery.")
    return set(sources),fixed,approval

def covers_goal(matches,selected,goal):
    # A change in capitalization can change the required output, even for a
    # selected feature ID. A partial match remains useful as separate evidence.
    return bool(len(matches)==1 and matches[0]["checked"]
        and selected<=set(matches[0]["sources"]) and matches[0]["behavior"]==goal)

def prepare(core,opt,state):
    """Only a reviewed procedure for this exact folder can enter automatic execution."""
    names=opt["files"]
    selected=set(names)
    explicit=opt.get("feature")
    matches=[]
    skipped=[]
    fixed=set(state.get("staged",[]))
    auto=opt["kind"] in ("qa","change","diagnose")
    disabled=opt.get("testing")=="source"
    if auto:
        ids=core.ice("scope").get("features")
        require(isinstance(ids,list),"Iceblock scope discovery did not complete. Nothing was run.")
        if opt.get("inplace") and opt["kind"]=="change":state["registry"]=sorted(ids)
        if explicit and explicit not in ids:ids=[*ids,explicit]
        for fid in ids:
            try:
                bound=core.ice("scope",fid)
                require(bound.get("checked") or bound.get("native"),
                    "No approved Iceblock feature for this exact folder.")
                sources,protected,approval=inspect(core,bound)
                # Protect reviewed inputs even for procedures outside the requested source scope.
                fixed.update(protected)
                if disabled or (explicit and fid!=explicit):continue
                if explicit and not bound.get("checked"):require(opt.get("full"),"This native suite requires Whole project.")
                touched=sorted(selected & sources)
                if explicit and not (opt.get("full") and (touched or not sources)):
                    require(selected<=sources,
                        "This feature does not cover every selected file. Choose its exact source or omit Feature for automatic discovery.")
                if not touched and (sources or not opt.get("full")):
                    skipped.append(dict(id=fid,reason="Outside the selected source scope"))
                    continue
                behavior=bound.get("behavior") or "Registered native test suite only"
                matches.append(dict(id=fid,behavior=behavior,exclusions=bound.get("exclusions",[]),
                    checked=bool(bound.get("checked")),native=bool(bound.get("native")),sources=touched,binding=bound,approval=approval,examples=bound.get("examples",0)))
            except (Refused,KeyError,TypeError,ValueError,OSError) as err:
                if fid==explicit:
                    if isinstance(err,Refused):raise
                    raise Refused("The requested Iceblock registration is incomplete.") from None
                if opt.get("inplace") and opt["kind"]=="change":
                    raise Refused("Cannot protect the stale Iceblock inputs for "+fid+". Review that registration or work on a private copy.") from None
                skipped.append(dict(id=fid,reason="Incomplete, stale or unavailable approval. Nothing executed."))
    frozen={workspace.key(n) for n in fixed}
    fixed={n for n in selected if workspace.key(n) in frozen}
    editable=[n for n in names if n not in fixed]
    require(opt["kind"]!="change" or editable,"All selected files are staged in Git or protected by a reviewed test. Use a private copy.")
    if fixed:
        path=Path(state["scope"])
        doc=document(path)
        doc["changes"]=[p for p in doc["changes"] if p[7:] not in fixed]
        state["scope"]=project.save(Path(state["base"])/"scope-fixed.json",doc)
    # An automatically selected adjacent test is not an oracle for an arbitrary owner goal.
    # A direct feature binding covers that named behavior only. Wider goals retain an open claim.
    direct=covers_goal(matches,selected,opt["goal"])
    for i,row in enumerate(matches):
        row["claim"]=project.CLAIM if direct else "ice-"+str(i+1)
    state.update(bindings=matches,editable=editable,discovery=skipped,explicit=bool(explicit))
    if direct:
        state["binding"]=matches[0]["binding"]
    public=[{k:r[k] for k in ("id","behavior","exclusions","examples","checked","native","claim")} |
            {"sources":len(r["sources"])} for r in matches]
    return dict(features=public,featureScope=public[0] if public else None,iceSkipped=skipped,
        sourceOnly=disabled,iceAuto=auto and not explicit and not disabled,feature=matches[0]["id"] if direct else None,
        protected=sorted(selected & fixed),editable=editable if opt["kind"]=="change" else [])

def rebind(view,state):
    """A revised or clarified objective has no implicit approval from the previous one."""
    if view["round"]==1 and not state.get("answer"):return
    matches=state.get("bindings",[])
    direct=not state.get("answer") and covers_goal(matches,set(view["files"]),view["goal"])
    state.pop("binding",None)
    view["feature"]=None
    if direct:
        state["binding"]=matches[0]["binding"]
        view["feature"]=matches[0]["id"]
    for i,row in enumerate(matches):
        row["claim"]=project.CLAIM if direct else "ice-"+str(i+1)
        view["features"][i]["claim"]=row["claim"]
    view["featureScope"]=view["features"][0] if matches else None

def verify(core,state):
    if state.get("identity"):
        require(state["identity"]==workspace.identity(core.source),"The project folder changed. Start a fresh review.")
    if "registry" in state:
        require(core.ice("scope").get("features")==state["registry"],"Iceblock registrations changed. Start a new project review.")
    for entry in state.get("bindings",[]):
        # revision also includes the tracked candidate bytes and changes after an approved edit.
        # Compare immutable authorization instead. The coordinator freezes exact subjects independently.
        frozen=entry["binding"]
        fresh=core.ice("scope",entry["id"])
        folder=(core.kit/"iceblock").resolve(strict=True)
        actual=(document(folder/"procedures"/frozen["project"]/entry["id"]/"current.json").get("approval")
                if frozen.get("native") else document(folder/"approvals"/frozen["project"]/"index.json")["features"][entry["id"]]["review"])
        if frozen.get("native") and actual==entry["approval"]:
            report=document(folder/"procedures"/frozen["project"]/entry["id"]/"reviews"/(actual+".json"))
            check_tools(report["inputs"]["native"]["env"])
        require(actual==entry["approval"] and
                {**fresh,"revision":None}=={**frozen,"revision":None},
                "An Iceblock procedure changed. Start a fresh review before running it.")

def runtime(flow,job,baseline=False):
    from . import procedures
    state,v=flow.s,flow.view
    procedures.verify(v,state)
    state.update(receipts={},current_ice=None,featureResults=[])
    entries=state.get("bindings")
    if entries is None:
        entries=[dict(id=v["feature"],claim=project.CLAIM)] if v.get("feature") else []
    verify(flow.core,state)
    if baseline:
        # The frozen examples already measure the empty draft. A new private
        # feature has no runnable implementation yet. Existing bindings still run.
        entries=[e for e in entries if not (e.get("generated") and
                 any(state["stamp"].get(n)==sha(b"\n") and n in state["newFiles"] for n in e["sources"]))]
    for entry in entries:
        fid=entry["id"]
        require(not any(c["op"]=="stop" for c in flow.db.pending(v["id"],job)),
                "Stop requested. Remaining tests will not be launched.")
        if state.get("identity"):
            require(workspace.identity(flow.core.source)==state["identity"],"The approved folder changed. Runtime tests stopped.")
        flow.log("evidence","Iceblock","Running approved procedure",fid,job)
        doc=flow.core.ice("review",fid)
        require(doc.get("run") and doc.get("seal_sha256"),"No current Iceblock receipt. No pass was inferred.")
        state["receipts"][entry["claim"]]=dict(run=doc["run"],seal=doc["seal_sha256"])
        report=procedures.summary(doc)
        if entry.get("checked") and not entry.get("native"):
            # A finite-only approval is useful, but the full native workflow is still open.
            report["finite"]=flow.core.finite(fid)
            flow.log("evidence","Iceblock",fid+" · examples "+report["finite"]["outcome"],
                     report["finite"].get("receipt","No complete receipt"),job)
        state["featureResults"].append(report)
        if not state["current_ice"] or doc.get("outcome")=="VIOLATION":state["current_ice"]=report
        flow.log("evidence","Iceblock",fid+" · "+doc.get("outcome","INCONCLUSIVE"),doc["run"],job)
        flow.save()
    if not baseline and v.get("procedure",{}).get("mode")=="snapshot":
        # Never attach these as checkout claims or grant a repair on their basis.
        state["featureResults"].extend(procedures.run_copy(flow,job))
        flow.save()
    elif not entries and not (baseline and state.get("bindings")):
        flow.log("evidence","Iceblock","Runtime · UNTESTED","Source only selected." if v.get("sourceOnly") else "No reviewed runtime procedure matched this checkout and scope.",job)
    if entries:
        verify(flow.core,state)
        project.snapshot(v,state)
    if baseline:
        state["runtimeBaseline"]=state["featureResults"]
        state.update(receipts={},current_ice=None,featureResults=[])
        return state["runtimeBaseline"]
    return state["featureResults"]

def witness(view):
    """The release also checks eligibility. Filter the displayed case to a changed, covered target."""
    result=view["result"]
    diff={d["name"] for d in view.get("diff",[])}
    targets=view.get("checkTargets",{})
    for claim,data in result.get("claims",{}).items():
        record=data["iceblock"]
        if record.get("outcome")!="VIOLATION" or not record.get("current"):continue
        case=record.get("witness_id") or (record.get("witness") or {}).get("id")
        if case and (not targets or targets.get(claim) in diff):
            return claim,case,record.get("witness") or {"id":case}
    return None


def source(flow,item):
    from . import source_probe
    state,v=flow.s,flow.view
    doc=state.get("planDoc")
    reference=state.get("planDigest")
    if not doc and state.get("proposal"):
        doc=document(Path(state["proposal"]))["plan"]
        reference=v.get("plan_sha256")
    if not doc:
        doc=project.write(Path(state["review"])/("diagnosis-"+item["job"]+".md"),v["goal"])
        reference=sha(v["goal"].encode())
    require(not v.get("plan_sha256") or reference==v.get("plan_sha256"),
            "The recorded plan reference changed. No Iceblock result was accepted.")
    report=source_probe.run(flow.core.data/"kit",flow.core.source,v["files"],v.get("markers",state["requested"]),
        state["stamp"],doc,site=v["form"]=="site",reference_sha256=reference,timeout=110,
        closed_world=v["form"] in ("site","web"),focus=state.get("approvedTargets"),each=v.get("each",False))
    data=dict(job=item["job"],stage=item["stage"],source=report,manifest=sha(encode(state["stamp"]).encode()),
        round=v["round"],plan=reference)
    seal=sha(encode(data).encode())
    path=project.save(Path(state["review"])/(item["job"]+"-"+item["stage"]+"-ice.json"),data)
    item.update(source=report,sourceSeal=seal,sourceRecord=path)
    flow.log("evidence","Iceblock",item["stage"].capitalize()+" · source "+report["outcome"],
             report["reason"],item["job"])
    flow.save()
    return report

def verify_examples(core,state):
    from . import procedures
    procedures.check_copy(core,state)
    for result in state.get("featureResults",[]):
        finite=result.get("finite")
        if finite and finite["outcome"] in ("TESTED","VIOLATION"):
            checked=core.reread(result["feature"],finite)
            require(checked==finite,"A reviewed example receipt changed. Request fresh QA.")

def verify_source(view,state):
    from . import trials,setup_flow,procedures
    trials.verify(view,state)
    procedures.verify(view,state)
    setup_flow.verify(view,state)
    current={state.get("repairBasisJob")}
    if view.get("reports"):current.add(view["reports"][-1]["job"])
    for item in view["proof"]:
        if item.get("role")=="review" and item["job"] not in current:continue
        if "sourceSeal" not in item or item["round"]!=view["round"]:continue
        path=Path(item["sourceRecord"])
        require(path.parent==Path(state["review"]) and path.resolve()==path and checkfile(path).is_file()
                and sha(path.read_bytes())==item["sourceSeal"] and document(path)["source"]==item["source"],
                "Iceblock evidence changed. "+("Obtain new QA before proceeding."
                  if item.get("role")=="review" and item["job"]!=state.get("repairBasisJob")
                  else "Revise the plan before proceeding."))
