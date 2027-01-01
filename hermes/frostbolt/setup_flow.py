"""Time-limited, one-chat approval of supplemental test evidence, outside v0.6's durable registry."""
from __future__ import annotations

from collections import ChainMap
from pathlib import Path
import json
import http.client
import secrets
import subprocess
from . import project, qa_lab, routes, supplies, trials, workspace
from .kit import BASE, sha
from .store import Refused, checkfile, encode, now, require

COMMANDS={"allow","allow-packages","allow-host","skip","refresh-setup"}
WINDOW=30*60*1000
DRIVERS=("qa_lab.py","routes.py","supplies.py","setup_flow.py")
CAPTION="Project tests report behavior of the measured copy. They cannot prove the entire feature."

def init(v,s):
    v["setup"]=dict(automatic=routes.description(v),checks=[],gaps=[],state="Scanning" if
                    v["kind"]!="plan" and not v.get("sourceOnly") else "No extra execution")
    s["projectTests"]={}
    s.pop("testDraftRecord",None)
    s.pop("activeTests",None)
    s.pop("pendingSetup",None)
    s.pop("skipSetup",None)

def recipe(task):
    return {key:task[key] for key in ("kind","label","root","entries","minimum","seconds","command","why","id","extra","host")} | dict(
        packages=[item["name"]+"@"+item["version"] for item in task["packages"]],
        download=[item["source"]+" · "+item["name"]+"@"+item["version"] for item in task["packages"] if item["source"]!="local"])

def editable(v,s):
    return [n for n in s.get("approvedTargets",[]) if not routes.protected(n) and n not in v.get("protected",[])]

def frozen(v,s,task):
    # A local grant may also cover the plan's named implementation edits.
    # A host grant is narrower: changing ANY file requires fresh consent.
    names=set(editable(v,s)) if not task["host"] else set()
    fixed={n:h for n,h in s["stamp"].items() if n not in names}
    return trials.digest(dict(id=v["id"],round=v["round"],goal=v["goal"],folder=s["path"],identity=s["identity"],
           plan=s.get("planDigest"),outputs=sorted(names),fixed=fixed,media=s.get("media",{}),
           suite=(s.get("suite") or {}).get("sha256") if v["kind"]=="change" else None,task=task["id"],
           tools={n:sha(checkfile(BASE/n).read_bytes()) for n in DRIVERS}))

def scan(flow,stage):
    v,s=flow.view,flow.s
    files=project.snapshot(v,s)
    if v["inplace"] and v.get("whole"):
        names,media,_=workspace.discover(flow.core.source)
        require(set(names)==set(v["files"]) and media==s["media"],
                "The indexed project changed. Stop this run and start a fresh project review.")
    tasks,gaps=routes.discover(flow.core,v,files,explicit=s.get("explicit"))
    if stage in ("build","repair"):
        # Re-inspect actual generated test files before the reviewer runs. Never
        # pre-authorize an unknown manifest, test or unsandboxed target.
        if any(routes.protected(n) for n in s.get("approvedTargets",[])):tasks=[]
        else:tasks=[t for t in tasks if not t["host"]]
    return tasks,gaps

def bind(flow,stage,tasks):
    v,s=flow.view,flow.s
    return trials.digest(dict(next=stage,run=v["id"],round=v["round"],manifest=s["stamp"],
                 group=[frozen(v,s,t) for t in tasks],mode=v["mode"],session=flow.session))

def admitted(flow,task):
    v,s=flow.view,flow.s
    return s.get("projectTests",{}).get(task["id"],{}).get("scope")==frozen(v,s,task)

def guard(flow,row):
    """Return before claim: an approval prompt never holds a worker reservation."""
    v,s=flow.view,flow.s
    stage=row["phase"]
    if stage not in ("build","repair","review","diagnose") or v.get("sourceOnly") or v["kind"]=="plan":
        return False
    if not v.get("setup"):init(v,s)
    if s.get("skipSetup")==v["round"]:
        v["setup"]["state"]="Skipped"
        s["activeTests"]=[]
        return False
    if stage=="diagnose" and v["kind"]!="diagnose":return False
    tasks,gaps=scan(flow,stage)
    actions=[t for t in tasks if not admitted(flow,t)]
    if not actions:
        s["activeTests"]=tasks
        v["setup"].update(checks=[recipe(t) for t in tasks],gaps=gaps,state="Approved" if tasks else "Built-in checks")
        if gaps:flow.log("evidence","Iceblock","Some project checks are unavailable"," · ".join(gaps)[:600])
        return False
    host=all(t["host"] for t in actions)
    group=[t for t in actions if t["host"]==host]
    network=any(t.get("online") for t in group)
    choices=["allow-host"] if host else ["allow-packages"] if network else ["allow"]
    if network and not host and any(not t.get("online") for t in group):choices.append("allow")
    choices.extend(["skip","stop"])
    code=secrets.token_hex(5)
    expiry=now()+WINDOW
    key=bind(flow,stage,group)
    preview=dict(next=stage,expires=expiry,key=key,host=host,online=network,checks=[recipe(t) for t in group],
                 editable=[] if host else editable(v,s),count=len(v["files"]),files=trials.digest(s["stamp"]))
    s.update(activeTests=[],pendingSetup=dict(next=stage,nonce=code,key=key,expires=expiry,choices=choices,
             display=trials.digest(preview),allowRepair=flow.formal_allowed,guide=flow.guidance))
    v["setup"].update(state="Approval needed",checks=[recipe(t) for t in tasks],gaps=gaps)
    v.update(phase="setup",running=False,paused=False,job="",choices=choices,code=code,setupRequest=preview)
    flow.log("decision","Iceblock","Prepared project tests · waiting for your approval",
          " · ".join(t["label"] for t in group)+". No additional project command has run.")
    flow.save()
    return True

def decide(flow,op,code,note):
    v,s=flow.view,flow.s
    hold=s.get("pendingSetup")
    require(v["phase"]=="setup" and hold and code==hold["nonce"]==v["code"] and not note and
            (op in hold["choices"] or op=="refresh-setup"),"Use the current test decision in the original chat.")
    row=flow.core.call("status")
    require(row.get("coordinator")=="dispatch" and row["phase"]==hold["next"] and row["round"]==v["round"]
         and not s.get("active") and not row.get("assignment"),"The project has moved. This approval is no longer valid.")
    if op=="stop":
        row=flow.core.call("cancel","--note=The owner stopped before running additional project tests.")
        s.pop("pendingSetup",None)
        v.pop("setupRequest",None)
        v["setup"]["state"]="Stopped"
        v["outcome"]="Stopped"
        flow.sync(row)
        flow.log("decision","You","Stopped before extra testing")
        return
    if op=="skip":
        s["skipSetup"]=v["round"]
        v["setup"]["state"]="Skipped"
        v["setup"]["gaps"].append("Extra project checks were declined. Only built-in and existing reviewed checks apply.")
        flow.log("decision","You","Skipped extra checks for this round")
    elif op!="refresh-setup":
        require(0<=hold["expires"]-now()<=WINDOW,"This request expired. Send Frostbolt: refresh-setup "+code+" for a new preview.")
        req=v["setupRequest"]
        require(trials.digest(req)==hold["display"],"The approval preview changed. Request a fresh preview.")
        from . import qa
        qa.verify(flow.core,s)
        qa.verify_source(v,s)
        items,gaps=scan(flow,hold["next"])
        group=[t for t in items if not admitted(flow,t) and t["host"]==req["host"]]
        require(group and bind(flow,hold["next"],group)==hold["key"] and [recipe(t) for t in group]==req["checks"],
            "The tools, dependencies or approval scope changed. Refresh the setup before proceeding.")
        for task in group:
            denied=task.get("online") and op!="allow-packages"
            require((op=="allow-host")==task["host"],"A trusted host action needs its own permission.")
            mark=dict(scope=frozen(v,s,task),granted=now(),decision=op,request=hold["key"],
                      status="declined" if denied else "allowed")
            s["projectTests"][task["id"]]=mark
        flow.log("decision","You","Approved project checks for this round",op+" · "+hold["key"][:16])
    flow.guidance=hold.get("guide","")
    flow.formal_allowed=bool(hold.get("allowRepair"))
    s.pop("pendingSetup",None)
    v.pop("setupRequest",None)
    flow.sync(row)
    flow.dispatch(row)

def summary(row):
    message=row["label"]+" · "+row["status"]
    if "passed" in row:message+=" · "+str(row["passed"])+" passed, "+str(row["failed"])+" failed, "+str(row["skipped"])+" skipped"
    if row.get("errors"):message+=" · "+str(row["errors"])+" errors"
    return message+" · "+row["reason"]

def stop(flow,job):
    return any(c["op"]=="stop" for c in flow.db.pending(flow.view["id"],job))

def measured(flow,task,lookup,job):
    v,s=flow.view,flow.s
    grant=s["projectTests"][task["id"]]
    if grant["status"]=="declined":
        return dict(status="SKIPPED",reason="Network setup was declined.")
    if grant.get("error"):return dict(status="INCONCLUSIVE",reason=grant["error"])
    stopped=lambda:stop(flow,job)
    if "materials" not in grant:
        try:
            grant["materials"]=supplies.collect(task,s["review"],grant["decision"]=="allow-packages",stopped)
            grant["materialsHash"]=trials.digest(grant["materials"])
        except (ValueError,OSError,KeyError,TypeError,IndexError,AttributeError,RuntimeError,Refused,subprocess.SubprocessError,http.client.HTTPException):
            if stopped():raise Refused("Stopped before dependency setup completed.") from None
            grant["error"]="The temporary dependencies did not verify. No test ran."
            flow.save()
            return dict(status="INCONCLUSIVE",reason=grant["error"])
        flow.save()
    require(grant["materialsHash"]==trials.digest(grant["materials"]),"The reviewed temporary dependencies changed.")
    def run_once():
        return qa_lab.run(flow.core,task,lookup,s.get("media",{}),stopped,grant["materials"])
    report=run_once()
    if report["status"]=="FAILED" and not task["host"]:
        second=run_once()
        if second!=report:return dict(status="INCONCLUSIVE",reason="The failure differed on an independent replay.")
        report["reproduced"]=True
    return report

def run(flow,row,overlay=None):
    v,s=flow.view,flow.s
    tasks=s.get("activeTests",[])
    if not tasks or v.get("sourceOnly") or s.get("skipSetup")==v["round"]:return []
    if row["role"]=="owner":return []
    job=row["job"]
    files=project.snapshot(v,s)
    stamps=dict(s["stamp"])
    if overlay:
        require(set(overlay)<=set(editable(v,s)),"A draft changed a project test or its protected inputs.")
        stamps.update(project.digests(overlay))
        files=ChainMap(overlay,files)
    results=[]
    for task in tasks:
        require(not stop(flow,job),"Stopped before running the next project test.")
        require(task["id"]==trials.digest({k:item for k,item in task.items() if k!="id"})[:20] and admitted(flow,task),
                "An approved project test changed. No additional code ran.")
        mark=s["projectTests"][task["id"]]
        flow.log("evidence","Iceblock","Checking "+task["label"],row["stage"]+" · "+task["command"],job)
        report=measured(flow,task,files,job)
        project.snapshot(v,s)
        result=dict(**report,id=task["id"],label=task["label"],command=task["command"],root=task["root"],
              scope=mark["scope"],approval=mark["request"],dependencySeal=mark.get("materialsHash"),
              run=secrets.token_hex(16),binding=v["id"],round=v["round"],subject=trials.digest(stamps),
              stage=row["stage"],job=job,measured=now(),plan=s.get("planDigest"))
        results.append(result)
        flow.log("evidence","Iceblock",summary(result),row["stage"]+" · "+result["run"],job)
    if results:
        seal=trials.digest(results)
        path=project.save(Path(s["review"])/("project-tests-"+secrets.token_hex(10)+".json"),results)
        row.update(projectChecks=results,projectSeal=seal,projectRecord=path)
        s.setdefault("projectRecords",{})[job+"/"+row["stage"]]=dict(seal=seal,path=path,round=v["round"])
        flow.save()
    return results

def verify(v,s):
    from . import case_review
    case_review.verify(v,s)
    book=s.get("projectRecords",{})
    seen=set()
    for row in [*v.get("proof",[]),*v.get("trialDrafts",[])]:
        if row.get("round")!=v["round"]:continue
        key=row["job"]+"/"+row["stage"]
        stamp=book.get(key)
        results=row.get("projectChecks")
        require(bool(results)==bool(stamp),"A project test report is missing.")
        if not stamp:continue
        seen.add(key)
        file=Path(stamp["path"])
        require(row.get("projectRecord")==str(file) and file.resolve()==file and file.parent==Path(s["review"])
            and row.get("projectSeal")==stamp["seal"]==trials.digest(results)
            and json.loads(checkfile(file).read_bytes())==results,"The project test report changed.")
        for report in results:
            require(report["binding"]==v["id"] and report["round"]==v["round"] and report["stage"]==row["stage"]
                and report["job"]==row["job"] and report["plan"]==s.get("planDigest") and
                (not row.get("examples") or row["examples"]["subject"]==report["subject"]),
                "A test result is from another project, plan or file version.")
    require(all(k in seen or item["round"]!=v["round"] for k,item in book.items()),"A test record disappeared.")
    for report in v.get("reports",[]):
        if report.get("round")!=v["round"]:continue
        checks=next((e.get("projectChecks") for e in v["proof"] if e["job"]==report["job"]),None)
        require(report.get("projectChecks")==checks,"The review summary no longer matches the test results.")

def plain(s):
    return "".join(c for c in str(s) if c.isprintable()).replace("`","ˋ")

def show(v,*,full=False):
    if not v or not v.get("setup"):return "Frostbolt prepares verification when you start a project. No setup form is required."
    info=v["setup"]
    req=v.get("setupRequest")
    lines=["**Iceblock · "+("Allow these project checks?" if req else "Verification setup")+"**"]
    if req:
        lines+=[("I prepared one additional check" if len(req["checks"])==1 else "I prepared "+str(len(req["checks"]))+" additional checks")+
                " for a fresh copy of the indexed files. Permission ends with this revision.",
                "```text\n"+plain(v["project"])+"\n"+str(req["count"])+" source files · "+req["files"][:16]+"\n```"]
        if req["host"]:
            lines+=["**Trusted Mac build** · Runs project code as your account, outside the sandbox. It may access files, services or the network. Allow only a project you trust. Any source edit requires fresh approval."]
        else:
            lines.append("The test processes run in a local macOS sandbox without network access. "
                         "Permission covers this revision, its fresh checks and any approved implementation changes listed below.")
        if req["online"]:
            lines.append("**Download permission** · Only the package names and versions listed below go to their public registries. No project files, credentials or install scripts. Downloads stay in this run’s private evidence folder.")
        if req["editable"]:
            lines.append("Approved implementation targets · "+str(len(req["editable"]))+"\n```text\n"+
                         "\n".join(plain(n) for n in req["editable"][:30])+"\n```"+
                         ("\nSee the exact remaining paths in the project pane." if len(req["editable"])>30 else ""))
    if info.get("testDraft"):
        lines.append(changes(info))
    if full or not req:
        lines.append("**Automatic**\n"+"\n".join("- "+r for r in info["automatic"]))
        if not req:lines.append("Project checks · "+info["state"])
    for task in (req or info)["checks"]:
        desc=task["label"]+" · "+task["why"]
        label="successful package build" if task["kind"]=="lake" else "at least "+str(task["minimum"])+" passed, no failures or skips"
        names=[plain(task["root"])+"  →  "+plain(task["command"]),label+" · "+str(task["seconds"])+"s"]
        if task["extra"]:names.append("Tools · "+", ".join(task["extra"]))
        if full and task["entries"]:names.extend(plain(n) for n in task["entries"])
        if task["packages"]:names.append("Dependencies · "+str(len(task["packages"]))+" packages")
        names.extend(task["download"])
        lines.append(desc+"\n```text\n"+"\n".join(names)+"\n```")
    if info["gaps"]:lines.append("**Coverage gaps**\n"+"\n".join("- "+x for x in info["gaps"][:12]))
    if req:
        code=v["code"]
        if now()>req["expires"]:
            lines.append("Request expired. Send `Frostbolt: refresh-setup "+code+"` or skip these checks.")
        else:
            labels={"allow":"Run offline checks", "allow-host":"Run the trusted Mac build",
                     "allow-packages":"Fetch the listed packages and run checks"}
            lines.append("**Reply in this chat within 30 minutes**\n"+"\n".join("- "+labels[op]+" · `Frostbolt: "+op+" "+code+"`" for op in v["choices"] if op in labels))
        lines.append("Continue without additional tests · `Frostbolt: skip "+code+"`  \nStop this project · `Frostbolt: stop "+code+"`")
    if full:
        for row in [*v.get("trialDrafts",[]),*v.get("proof",[])]:
            if row["round"]==v["round"] and row.get("projectChecks"):
                lines.append("**"+row["stage"].capitalize()+" · "+row["role"]+"**\n"+
                      "\n".join("- "+summary(item) for item in row["projectChecks"])+"\nReceipt `"+row["projectSeal"]+"`")
    return "\n\n".join(lines)

def changes(info):
    edits=info["testDraft"]["changes"]
    return ("**New test draft** · Expected values corrected from the frozen rule before running tests. "
            "Existing tests are unchanged. These values provide no independent confirmation of that rule.\n"
            +"\n".join("- "+plain(row["file"])+" line "+str(row["line"])+" · "+row["call"]+
                str(tuple(row["args"]))+" · "+str(row["proposed"])+" → "+str(row["expected"]) for row in edits))

def stage_summary(v):
    if not v.get("setup"):return ""
    items=[item for item in v["proof"] if item["round"]==v["round"] and item.get("projectChecks")]
    gaps=v["setup"]["gaps"]
    if not items and not gaps and not v["setup"].get("testDraft"):return ""
    rows=["**Project checks**"]
    if v["setup"].get("testDraft"):rows.append(changes(v["setup"]))
    if items:rows.extend(summary(item) for item in items[-1]["projectChecks"])
    rows.extend(gaps[:3])
    rows.append("Use `Frostbolt: setup` for the selected tools and evidence.")
    return "  \n".join(rows)
