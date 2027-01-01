"""Compile frozen, goal-grounded examples to local Iceblock 0.6 procedures.

Registration is machine policy for this new private run only. It never enrolls an
owner's checkout, authorizes project scripts or changes a prior registration.
All executable assets are fixed plugin files. A model supplies data only.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
from types import SimpleNamespace
import re
import secrets

from . import project, workspace, trials, ice_setup, requirements
from .kit import BASE, COMMANDS, Coordinator, sha
from .store import require, checkfile, directory, encode

REVIEWER = "Frostbolt built-in adapter policy v1 (automatic, private run only, no human signature)"
POLICY = """The owner goal and frozen pre-build examples define the only executable obligations.
Observe the approved public inputs using the fixed offline adapters. Bind the original examples,
test controls, interpreter and monitored files to this private project. Keep the subject separate
from the control fixtures. Require all native checks, no skips, two good controls, two planted
fault controls and two stable subject runs. A pass covers only those finite cases. Other project
test results, proofs, manual observations and goals outside those examples remain separate.
"""
RUNTIME = ("procedure_runtime.py", "web_checks.cjs", "type_checks.cjs", "trial_runner.py", "source_probe.py", "cell.py", "proof_tools.py", "provers.py", "contracts.py", "source_rules.py")
POLICY_FILES = ("procedures.py", "procedure_entry.py", "procedure_runtime.py")
WEB = (".html",".htm",".js",".mjs",".cjs",".css")
CODE = {"py", "js", "ts"}
BOUNDARY = "A feature pass covers the listed cases on this revision. It does not certify the entire project."


def eligible(options):
    return (options.get("testing") == "auto" and not options.get("inplace")
            and not options.get("manual") and options["kind"] in ("change","qa"))


def stage(root):
    """Before the first coordinator snapshot. Never copy this folder into exports."""
    label = "Iceblock-" + secrets.token_hex(8)
    folder = root / label
    folder.mkdir(mode=0o700)
    script = checkfile(BASE/"procedure_entry.py").read_bytes()
    for name, data in (("checks.py",script),("POLICY.md",POLICY)):
        project.write(folder/name, data)
    return label


def private(flow):
    v, s, core = flow.view, flow.s, flow.core
    base = core.data / "runs" / v["id"]
    if s.get("copyKey"):
        require(re.fullmatch("[0-9a-f]{24}",s["copyKey"]),"Invalid verification copy.")
        base=base/"verification"/s["copyKey"]
    root = base / "project"
    require(re.fullmatch("[0-9a-f]{24}", v["id"]) and not v["inplace"] and not v["sourceOnly"]
            and root.resolve(strict=True) == root == core.source == Path(s["path"]) == Path(v["project"])
            and workspace.identity(root)==s["identity"] and core.kit == core.data / "kit"
            and v["mode"]=="auto" and v["kind"] in ("change","qa"), "Only the current private project can receive a generated procedure.")
    prefix = s["procedureFolder"]
    require(re.fullmatch("Iceblock-[a-f0-9]{16}",prefix), "Invalid private test directory.")
    paths = [prefix+"/checks.py",prefix+"/POLICY.md"]
    require(not set(paths).intersection(v["files"])
            and workspace.fingerprint(root,paths) == {paths[0]:sha(checkfile(BASE/"procedure_entry.py").read_bytes()),
                    paths[1]:sha(POLICY.encode())}, "The protected private test runner changed.")
    return paths


def wrong(value):
    if type(value) is bool: return not value
    if type(value) is int: return 0 if value else 1
    if type(value) is float: return 0.0 if value else 1.0
    if type(value) is list: return [] if value else [1]
    if type(value) is dict: return {} if value else {"fault":1}
    if value is None: return 1
    return "Mismatch" if value != "Mismatch" else "Other"


def compile_cases(rows):
    cases, examples, faults = [], [], {}
    samples = dict(reference={},regression={})
    for row in rows:
        key = row["id"]
        sample = row["expect"]
        observed = sample
        bad = wrong(sample)
        alternate = bad
        inp = {k:x for k,x in row.items() if k not in ("id","expect","basis","label")}
        if row["kind"]=="table" and row.get("op")=="records":
            # Every sampled cell remains correct. Only a full read can catch
            # the extra row, which must itself be a well-formed CSV record.
            alternate = bad = [*sample, sample[-1]]
        if row["kind"]=="web" and row["check"][0]=="contains":
            inp["containsText"] = sample
            observed, alternate = True, False
            bad = "x" if sample != "x" else "y"
        if row.get("excludeText"):
            bad = row["excludeText"]
            sample = "Before" if bad.strip().casefold()!="before" else "Initial"
            observed, alternate = True, False
        cases.append(dict(id=key,**inp))
        examples.append(dict(id=key,input=inp,expected={"value":observed}))
        samples["reference"][key] = sample
        samples["regression"][key] = bad
        faults[key] = {"value":alternate}
    return cases, examples, faults, samples


def batches(v, targets, rows):
    """Partition bulk field checks before the upstream per-profile record limits."""
    pages = {r["file"] for r in rows if r["kind"]=="web"}
    resources = [n for n in v["files"] if n.lower().endswith((".js",".mjs",".cjs",".css"))] if pages else []
    selected = targets or v["files"]
    checked = {r["file"] for r in rows if r["kind"] in CODE}
    required = [n for n in selected if n not in checked and n.lower().endswith(WEB)
                and (n in pages or n in resources)] if pages else []
    def expand():
        for row in rows:
            if row["file"] != "@targets":
                yield row
            else:
                for i, n in enumerate(targets,1):
                    yield dict(row, file=n, id=row["id"]+"-"+str(i))
    current, files, size = [], {}, 0
    for row in expand():
        names = [row["file"]]
        if row["kind"]=="web":names.extend(resources)
        budget = len(trials.canonical(row)) + 2*len(trials.canonical(row["expect"])) + 250
        if current and (len(files.keys() | set(names)) > 100 or size+budget > 148000 or len(current)>=300):
            yield current,list(files),[n for n in required if n in files]
            current,files,size=[],{},0
        current.append(row)
        files.update(dict.fromkeys(names))
        size += budget
    if current:
        yield current,list(files),[n for n in required if n in files]


def checked_call(core, action, fid, *extra):
    reply = core.process(COMMANDS[2],[action,core.source,"--feature",fid,*extra])
    require(reply.returncode==0,"Iceblock rejected the generated "+action+" request. No pass was inferred.")
    return json.loads(reply.stdout)


def install(flow, suite, index, rows, sources, web_targets):
    from . import qa
    v, s, core = flow.view, flow.s, flow.core
    entry, rule = private(flow)
    pid = sha(os.fsencode(core.source))
    fid = "run-"+v["id"][:10]+"-r"+str(v["round"])+"-"+str(index)
    folder = core.kit/"iceblock/profiles"/pid/fid
    require(not os.path.lexists(folder) and folder.resolve()==folder
            and fid not in core.ice("scope")["features"],"A private profile already exists. Nothing was replaced.")
    ice_setup.procedure_path(core,fid)
    (folder/"assets").mkdir(mode=0o700,parents=True,exist_ok=False)
    adapter = trials.adapter_python()
    require(adapter.is_absolute() and adapter.resolve(strict=True).is_file(), "The isolated interpreter is unavailable.")
    cases,examples,faults,fixtures = compile_cases(rows)
    ref = s["suite"]["sha256"]
    recipe = dict(version=1,run=v["id"],round=v["round"],suite=ref,root=str(core.source),
                  python=str(adapter),interpreter=sha(adapter.read_bytes()),tools={n:suite["tools"][n] for n in RUNTIME},
                  cases=cases,sources=sources,webTargets=web_targets,
                  responsive=bool(re.search(r"(?i)\b(responsive|mobile|phone-sized|narrow screens?)\b",v["goal"])))
    behavior = str(len(rows))+" frozen behavior "+("case" if len(rows)==1 else "cases")+" · "+trials.short(v["goal"],108)
    limits = [BOUNDARY,"Other inputs, environments and judgments outside the examples. These are synthetic adapter controls."]
    claim = dict(format="riptide-claim/1",feature=fid,version=1,behavior=behavior,
        requirement=dict(id="owner-"+ref[:24], text="Match the frozen observations for "+trials.short(v["goal"],1550)+
                  " · Suite SHA-256 "+ref, authority="Owner request and separately generated expectations. "+REVIEWER,references=[rule]),
        domain=dict(input="object",output="object",limits="Only the literal inputs and interaction sequences in the frozen suite."),
        examples=examples,faults=faults,sources=sources,exclusions=limits,standards=[])
    driver = dict(kind="python",entry="assets/observe.py",timeout=115,support=[],policy="tracked",
                  specimens=dict(good="reference",faulty="regression",subject="candidate"))
    assets = {"assets/"+n:checkfile(BASE/n).read_bytes() for n in RUNTIME}
    assets.update({"assets/recipe.json":trials.canonical(recipe),"assets/fixtures.json":trials.canonical(fixtures),
        "assets/observe.py":checkfile(BASE/"procedure_entry.py").read_bytes(),
        "claim.json":trials.canonical(claim),"driver.json":trials.canonical(driver),"guide.md":POLICY.encode()})
    for name, body in assets.items():
        require(name not in {"assets/"+n for n in RUNTIME} or sha(body)==suite["tools"][Path(name).name],
                "A packaged adapter changed since test design.")
        project.write(folder/name,body)
    inspected = checked_call(core,"inspect",fid)
    pins = inspected["reviewed_inputs"]
    require(inspected["previous_version"] is None and pins["root"]==str(core.source) and pins["feature"]==fid
            and pins["references"]=={rule:sha(POLICY.encode())} and inspected["source"]=={n:s["stamp"][n] for n in sources}
            and {**pins["assets"],**pins["metadata"]}=={n:sha(body) for n,body in assets.items()},
            "Iceblock did not confirm the frozen driver, references and sources.")
    label = checked_call(core,"pin",fid,"--fingerprint",inspected["fingerprint"],"--reviewer",REVIEWER)
    # Only the pre-installed fixed entry can be selected. The native run gets
    # no expected answers, custom command, control permission or network grant.
    spec = dict(version=1,runner="python",entry=entry,args=[str(folder/"assets"),sha(assets["assets/recipe.json"])],
                format="counts",min_passed=len(rows),min_total=len(rows),max_skipped=0,timeout=120,env={},protected=[rule])
    preview = ice_setup.inspect(core,fid,spec)
    require(preview["inputs"]["checked_feature"]==label["review"], "The registered example set changed.")
    private(flow)
    approval = ice_setup.publish(core,preview,REVIEWER)
    bound = core.ice("scope",fid)
    selected, fixed, stamp = qa.inspect(core,bound)
    require(bound["checked"] and bound["native"] and bound["behavior"]==behavior and stamp==approval
            and selected==set(sources) and fixed=={entry,rule} and bound["examples"]==len(rows),
            "The new Iceblock procedure is incomplete.")
    return dict(id=fid,behavior=behavior,exclusions=limits,checked=True,native=True,
        sources=sources,binding=bound,approval=approval,examples=len(rows),generated=True,
        claim=project.CLAIM if index==1 else "generated-"+str(index))


def reset(v,s):
    v.pop("procedure",None)
    s.pop("procedureSeal",None)
    s.pop("reviewSeal",None)
    s.pop("copyAudit",None)
    if not any(x.get("generated") for x in s.get("bindings",[])):return
    s["bindings"]=[x for x in s["bindings"] if not x.get("generated")]
    v["features"]=[x for x in v["features"] if not x.get("generated")]
    v["featureScope"]=v["features"][0] if v["features"] else None
    v["feature"]=None
    s.pop("binding",None)


def citations(goal, cases, rules, links=()):
    """Trace literal references. A quote does not establish semantic coverage."""
    clauses=requirements.clauses(goal)
    trace=[]
    known={row["id"] for row in [*cases,*rules]}
    # A designer can quote several sentences together. Retain that context
    # without claiming that one formula independently tests every sentence.
    shared={}
    for item in [*cases,*rules]:
        basis=item.get("basis")
        if (item.get("derived") or not isinstance(basis,str) or basis not in goal or
                (item.get("kind")=="lean" and not item.get("required_statement"))):continue
        pieces=requirements.clauses(basis)
        if len(pieces)>1:
            for piece in pieces:
                shared.setdefault(piece.rstrip(".!?"),[]).append(item["id"])
    for at,clause in enumerate(clauses):
        direct=[]
        for item in [*cases,*rules]:
            basis=item.get("basis")
            if (not item.get("derived") and isinstance(basis,str) and len(basis.strip())>=2
                    and basis in clause and (item.get("kind")!="lean" or item.get("required_statement"))):
                direct.append(item["id"])
        methods=[dict(method=m["method"],ids=m["ids"]) for m in links if m["clause"]==at]
        mapped=[i for m in methods for i in m["ids"]]
        require(set(mapped)<=known,"A requirement refers to a missing observation.")
        entry=dict(text=clause,cases=list(dict.fromkeys([*direct,*mapped])))
        if methods:
            entry.update(methods=methods,quoted=direct)
        context=[i for i in shared.get(clause.rstrip(".!?"),[]) if i not in entry["cases"]]
        if context:
            entry["sharedQuote"]=list(dict.fromkeys(context))
        trace.append(entry)
    return trace


def procedure_cases(suite):
    cases=[r for r in suite["cases"] if r.get("op")!="catalog"]
    for rule in suite.get("obligations",[]):
        if rule["kind"]=="lean" and rule.get("required_statement"):
            cases.append(dict(kind="statement",id=rule["id"],file=rule["file"],basis=rule["basis"],
                              header=rule["required_statement"],expect=True))
    return cases


def prepare(flow):
    v,s = flow.view,flow.s
    suite = trials.verify(v,s)
    cases = procedure_cases(suite)
    exact=any(c["kind"]=="statement" for c in cases)
    steps = ["Check the frozen source inventory and reviewed changes."]
    gaps = list(suite["limits"])
    if cases:steps.append("Run the independent examples twice in isolation and compare the observations.")
    steps.extend(suite.get("derived",[]))
    if suite["obligations"]:steps.append("Run the selected property and proof checks and report their exact assumptions.")
    goal=v["goal"]+("\n"+s["answer"] if s.get("answer") else "")
    trace=citations(goal,[c for c in cases if c["kind"]!="statement"],suite["obligations"],suite.get("references",[]))
    plan = dict(version=1,mode="open",round=v["round"],suite=s["suite"]["sha256"],steps=steps,limits=gaps,trace=trace,
                generated=[],examples=0,sources=0,boundary=BOUNDARY)
    if v.get("feature"):
        plan.update(mode="existing",summary="Use the exact reviewed feature already registered for this checkout.")
    elif v["sourceOnly"]:
        plan.update(mode="source",summary="Source only selected. No runtime procedure will run.")
    elif not cases or (suite["origin"]!="Test designer" and not (exact and suite["origin"]=="Project verification")):
        plan.update(summary="No independent runnable behavior cases. The feature remains open.")
    elif v["mode"]!="auto":
        plan.update(summary="Automatic test design is off. Run an automatic private review for a full procedure.")
    else:
        targets=s["suite"]["targets"]
        groups=list(batches(v,targets,cases))
        reasons=[]
        if any(len(names)>100 for _,names,_ in groups) or len(groups)>96:
            reasons.append("One connected browser dependency set or the number of groups exceeds this Iceblock version’s profile budget.")
        if any(len(n)>512 or s["stamp"].get(n) in (None,sha(b"")) for _,names,_ in groups for n in names):
            reasons.append("A required source is empty or its path cannot be represented by this Iceblock version.")
        if any(c["kind"]=="web" and c["check"][0]=="count" and c["expect"]>1000 for c in cases):
            reasons.append("A page count exceeds the adapter control budget.")
        if any(c["kind"]=="web" for c in cases) and not any(c.get("steps") for c in cases):
            gaps.append("No browser journey with a user action was specified.")
        behavior=[c for c in cases if c["kind"]!="structure" and not c.get("derived")]
        if len(behavior)==1 and behavior[0]["kind"] in CODE:
            reasons.append("A standalone function needs more than one behavior example.")
        if reasons:
            gaps.extend(reasons)
            plan.update(summary="The procedure is incomplete. The individual checks still run.")
        else:
            use_copy=bool(v["inplace"] or v["kind"]=="diagnose" or not s.get("procedureFolder"))
            records=[] if use_copy else [install(flow,suite,i,*batch) for i,batch in enumerate(groups,1)]
            selected=set().union(*(set(names) for _,names,_ in groups))
            missing=sum(not item["cases"] for item in trace)
            if missing:
                gaps.append("One part of the request has no direct example or rule citation. Review its coverage separately."
                            if missing==1 else str(missing)+" parts of the request have no direct example or rule citation. Review their coverage separately.")
            left=sorted(set(targets)-selected)
            if left:
                gaps.append(str(len(left))+" edit targets have no direct behavior example. Their source and other project checks remain separate.")
            for entry in records:
                s["bindings"].append(entry)
                v["features"].append({k:entry[k] for k in ("id","behavior","exclusions","checked","native","examples","generated","claim")}
                                     | {"sources":len(entry["sources"])})
            count=sum(len(rows) for rows,_,_ in groups)
            if records:
                s["binding"]=records[0]["binding"]
                v["feature"]=records[0]["id"]
                v["featureScope"]=next(x for x in v["features"] if x["id"]==v["feature"])
                plan.update(mode="generated",summary="Generated private procedure · "+str(count)+(" frozen case" if count==1 else " frozen cases")+" · "+str(len(selected))+(" source file." if len(selected)==1 else " source files."))
            else:
                plan.update(mode="snapshot",summary="Run the generated procedure on a byte-checked private snapshot. Its receipt cannot authorize the original checkout.")
                steps.append("Copy only named sources into isolated review storage. Leave the original project and its test permissions unchanged.")
                gaps.append("Snapshot results apply to the observed files only. A direct checkout verdict requires an exact local registration.")
            plan.update(generated=[e["id"] for e in records],examples=count,sources=len(selected),uncovered=left[:12])
            if any(c["kind"]=="web" for c in cases):
                steps.append("Replay the journeys at 390 × 844. Check reachable controls and a rendered page"+(" that fits the screen." if any(r["kind"]=="web" and r["check"][0]=="fits" for r in cases) else "."))
            if any(c["kind"] in CODE for c in cases):
                steps.append("Exercise each function signature in a fresh isolated process and require a usable return value.")
            if exact:
                steps.append("Require the owner’s literal standalone theorem header. Check its proof and listed axioms using the pinned Lean compiler. Another provable statement does not qualify.")
            if any(c["kind"] not in CODE | {"web","statement","structure"} for c in cases):
                steps.append("Read the data independently and check for malformed records, missing content or ambiguous structure.")
            steps.extend(["Require all "+str(count)+" native checks with zero skips. Run the healthy and planted-fault controls twice each.",
                          "Repeat the candidate twice. Reopen the sealed Iceblock receipts on this exact revision."])
    steps.append("Report gaps and any reproduced failure to independent QA. Acceptance stays with you.")
    plan["limits"]=list(dict.fromkeys(gaps))
    v["procedure"]=plan
    s["procedureSeal"]=trials.digest(plan)
    flow.log("evidence","Iceblock","Verification procedure",plan["summary"])


def verify(v,s):
    if not s.get("procedureSeal") and not v.get("procedure"):return
    plan=v.get("procedure",{})
    records=[r for r in s.get("bindings",[]) if r.get("generated")]
    if plan.get("mode")=="snapshot" and v.get("reports"):
        latest=v["reports"][-1]
        if latest.get("round")==v["round"] and latest.get("job")==s.get("copyAudit",{}).get("job"):
            require(s["copyAudit"]["results"]==[r for r in latest["features"] if r.get("snapshot")],
                    "The displayed snapshot evidence changed. Request fresh QA.")
    require(trials.digest(plan)==s.get("procedureSeal") and plan["suite"]==s["suite"]["sha256"]
            and plan["round"]==v["round"] and plan["generated"]==[r["id"] for r in records]
            and (not records or (not v["inplace"] and v["feature"]==records[0]["id"] and
                 s["binding"]==records[0]["binding"] and records[0]["claim"]==project.CLAIM)),
            "The generated verification procedure changed. Review a fresh plan.")
    if s.get("reviewSeal"):
        require(v.get("reports") and trials.digest(v["reports"][-1])==s["reviewSeal"],
                "The displayed QA report or feature evidence changed. Request fresh QA.")


SUMMARY_FIELDS=("outcome","feature","run","witness","witness_id","reason","coverage",
                "controls","native","current","complete","seal_sha256")


def summary(doc):
    return {k:doc[k] for k in SUMMARY_FIELDS if k in doc}


def run_copy(flow, job):
    """A simple receipt relay would be wrong. Run on an exact private snapshot
    and keep the independent result outside the original coordinator's claims.
    """
    v,s,core=flow.view,flow.s,flow.core
    verify(v,s)
    require(v["procedure"]["mode"]=="snapshot" and not v.get("feature") and not v["sourceOnly"],
            "An isolated review is not available for this request.")
    suite=trials.verify(v,s)
    groups=list(batches(v,s["suite"]["targets"],procedure_cases(suite)))
    selected=sorted(set().union(*(set(names) for _,names,_ in groups)))
    require(len(selected)==v["procedure"]["sources"] and sum(len(batch) for batch,_,_ in groups)==v["procedure"]["examples"]
            and set(selected).issubset(v["files"]),"The expected verification inputs changed.")
    live=project.snapshot(v,s)
    key=secrets.token_hex(12)
    base=core.data/"runs"/v["id"]/"verification"/key
    root=base/"project"
    require(re.fullmatch("[0-9a-f]{24}",v["id"]) and root.resolve()==root and not os.path.lexists(base),
            "A verified private directory is required.")
    directory(base)
    root.mkdir(mode=0o700)
    stamps={n:s["stamp"][n] for n in selected}
    for n in selected:
        workspace.legal(n,existing=True)
        directory((root/n).parent)
        project.write(root/n, live[n])
    require(workspace.fingerprint(root,selected)==stamps,"The copied inputs changed before verification.")
    folder=stage(root)
    clone=Coordinator(core.data,root,{},lambda:None)
    # This private checkout is a new QA subject. It never owns an assignment,
    # the original task's credentials or any edit permission.
    shadow=SimpleNamespace(core=clone,view=dict(v,kind="qa",inplace=False,project=str(root),files=selected),
        s=dict(path=str(root),identity=workspace.identity(root),stamp=stamps,procedureFolder=folder,
               suite=s["suite"],copyKey=key))
    results=[]
    for i,batch in enumerate(groups,1):
        require(not any(c["op"]=="stop" for c in flow.db.pending(v["id"],job)),
                "Stop requested. Skipping remaining snapshot tests.")
        entry=install(shadow,suite,i,*batch)
        flow.log("evidence","Iceblock","Verifying a private snapshot",entry["id"],job)
        doc=clone.ice("review",entry["id"])
        require(doc.get("current") and doc.get("run") and doc.get("seal_sha256"),
                "Iceblock did not return a current snapshot receipt.")
        results.append(dict(summary(doc),snapshot=True))
        flow.log("evidence","Iceblock","Snapshot · "+doc["outcome"],doc["run"],job)
    project.snapshot(v,s)
    require(workspace.fingerprint(root,selected)==stamps,"Snapshot bytes changed during the review.")
    s["copyAudit"]=dict(job=job,root=str(root),id=v["id"],identity=shadow.s["identity"],stamps=stamps,
                        results=results,seal=trials.digest(results),suite=s["suite"]["sha256"])
    return results


def check_copy(core, state):
    rec=state.get("copyAudit")
    if not rec:return
    root=Path(rec["root"])
    expected=core.data/"runs"/rec["id"]/"verification"
    require(root.parent.parent==expected and root.name=="project" and root.resolve(strict=True)==root
            and workspace.identity(root)==rec["identity"] and rec["suite"]==state["suite"]["sha256"]
            and rec["seal"]==trials.digest(rec["results"]) and workspace.fingerprint(root,rec["stamps"])==rec["stamps"]
            and all(state["stamp"].get(n)==h for n,h in rec["stamps"].items()),
            "The private verification snapshot changed. Obtain fresh QA.")
    clone=Coordinator(core.data,root,{},lambda:None)
    for r in rec["results"]:
        command=["evidence",root,"--feature",r["feature"],"--run",r["run"],"--seal",r["seal_sha256"],"--json"]
        done=clone.process(COMMANDS[1],command,timeout=120)
        fresh=json.loads(done.stdout)
        require(done.returncode=={"TESTED":0,"VIOLATION":1,"UNTESTED":2,"INCONCLUSIVE":2}.get(r["outcome"])
                and fresh.get("current") and dict(summary(fresh),snapshot=True)==r,
                "The verification snapshot receipt changed. Obtain fresh QA.")


def referenced_outcomes(plan, report):
    """Display only the last reviewed observation on exactly the planned suite."""
    examples = (report or {}).get("examples") or {}
    if (not report or report.get("round") != plan["round"] or examples.get("suite") != plan["suite"]
            or examples.get("round") != plan["round"] or examples.get("job") != report.get("job")):
        return {}
    statuses = {item["id"]:item["status"] for item in examples.get("checks", [])}
    for rule in examples.get("verification", []):
        states = [obs["status"] for obs in rule["results"]]
        if "VIOLATION" in states:
            statuses[rule["id"]] = "VIOLATION"
        elif states and all(x in ("TESTED","VERIFIED") for x in states):
            statuses[rule["id"]] = "VERIFIED rule" if "VERIFIED" in states else "TESTED"
        else:
            statuses[rule["id"]] = "INCONCLUSIVE"
    return statuses


def describe(v):
    if not v:return "Start a Frostbolt project first."
    plan=v.get("procedure")
    if not plan:
        return "There is no generated procedure in this record. A new automatic run creates a fresh one. Earlier evidence stays unchanged."
    lines=["**Iceblock · verification procedure**",plan["summary"],""]
    lines.extend(str(i)+". "+text for i,text in enumerate(plan["steps"],1))
    lines+=["","**Frozen behavior and source checks**" if "Python source constraints" in v["testSuite"].get("adapters",[]) else "**Frozen behavior cases**"]
    for row in v["testSuite"]["cases"]:
        if row.get("op")=="catalog":continue
        lines.append("- "+row["id"]+" · "+row["file"]+" · "+row["label"]+" → "+trials.short(encode(row["expect"]),200))
    for rule in v["testSuite"].get("obligations",[]):
        if rule.get("required_statement"):
            lines.append("- "+rule["id"]+" · "+rule["file"]+" · Lean · "+rule["required_statement"])
    if plan.get("trace"):
        reports=v.get("reports") or []
        statuses=referenced_outcomes(plan,reports[-1] if reports else None)
        lines+=["","**Owner request and test references**","A link identifies a scoped check. It may cover only part of the sentence. Results refer to the reviewed revision."]
        for item in plan["trace"]:
            ids=item["cases"]
            outcomes=[statuses.get(x,"Pending") for x in ids]
            state=("No direct citation" if not ids else "VIOLATION" if "VIOLATION" in outcomes else
                   "INCONCLUSIVE" if "INCONCLUSIVE" in outcomes else "Pending" if "Pending" in outcomes else "Linked checks passed")
            lines.append("- "+item["text"]+" → "+state+(" · "+", ".join(ids) if ids else ""))
            if item.get("sharedQuote"):
                lines.append("  - Also quoted with other requirements by "+", ".join(item["sharedQuote"])+". This alone adds no direct evidence.")
            for method in item.get("methods",[]):
                lines.append("  - "+method["method"]+" · "+", ".join(method["ids"]))
    if plan["limits"]:lines+=["","**Coverage limits**",*["- "+s for s in plan["limits"]]]
    reports=v.get("reports",[])
    if reports and reports[-1].get("round")==v["round"]:
        for row in reports[-1].get("features",[]):
            lines+=["",("Snapshot · " if row.get("snapshot") else "")+row["feature"]+" · "+row["outcome"]+" · controls "+str(row.get("controls","pending"))]
            if row.get("run"):lines.append("Receipt `"+row["run"]+"` · seal `"+row["seal_sha256"]+"`")
    lines+=["",BOUNDARY,"Suite `"+plan["suite"]+"`","`Frostbolt: tests` shows individual results. `Frostbolt: setup` lists separate project permissions."]
    return "\n".join(lines)
