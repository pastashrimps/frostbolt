"""Drive only the next action returned by the release coordinator, inside a user turn."""
from __future__ import annotations
import os
import json
from pathlib import Path
import re
import secrets
from . import project, roles, qa, ice_setup, assist, trials, verification, setup_flow, procedures
from .kit import Coordinator
from .store import Store, Refused, now, require, exclusive

HELP="""**Frostbolt · one-chat projects**

Send `Frostbolt: autopilot web Build a reading tracker. Add nonempty titles to the list and reject blank ones.` for a private build with automatic test design, one draft correction if needed and independent QA. You decide what to keep. Use `start` for a plan checkpoint. For an existing project, add its folder on its own line.

```text
Frostbolt: start Improve empty states across the app
Copy from: ~/Documents/ReadingList
```

Use `qa` instead of `start` for review only. Frostbolt prepares the verification setup. If an additional project test needs permission, reply with the approval shown here or skip it. Use `Frostbolt: setup` to see the selected tools and gaps. `Testing: source` skips execution for a run. Use `Workspace:` only for a trusted original checkout. `Files:` is optional. Iceblock creates examples from the goal, checks the source and runs applicable reviewed procedures. Use `Frostbolt: procedure` for the full generated plan and `Frostbolt: tests` to inspect coverage. Automatic examples are scoped to supported isolated checks. They cannot authorize a project script.

Use `Frostbolt: tools` to check the local verification tools and `Frostbolt: proofs` to inspect measured properties, models, theorem statements and assumptions. Try `Frostbolt: autopilot python Write clamp_score(score). Clamp integer scores to the range 0–100 and preserve values inside it.` Supported Lean 4 declarations can be checked in a project or with `autopilot lean`. An automatic check cannot authorize a package build.

Fresh workers take turns. Autopilot can proceed after an unblocked private plan review. Original checkout edits always need plan approval. Type `Frostbolt: status` to recover your place. Nothing is released."""

def list_names(names,limit=12):
    snippet=", ".join(names[:limit])
    return snippet+(" … and "+str(len(names)-limit)+" more. See the complete list in the pane." if len(names)>limit else "")

def ice_summary(item):
    label=item.get("outcome","UNTESTED")
    cases=item.get("coverage") or {}
    total=cases.get("required")
    count=(" · "+str(cases.get("observed",0))+"/"+str(total)+" probes") if total else ""
    native=item.get("native") or {}
    if native.get("outcome"):
        count+=" · native "+native["outcome"]
        if native.get("passed") is not None:count+=" ("+str(native["passed"])+" passed)"
        if native.get("reason"):count+=" · "+native["reason"]
    if item.get("finite"):count+=" · examples "+item["finite"]["outcome"]
    return label+count

TRANSFERABLE={"question","decision","findings","objection","approval","research","design"}
DECISIONS={"answer","revise","approve","accept-plan","use-tree","owner-build","submit","retest","reconcile-qa","repair",
           "diagnose","accept","accept-gaps","stop","continue","manual","auto","recover","export"} | setup_flow.COMMANDS
def safe_reason(exc):
    return str(exc) if isinstance(exc,Refused) else "A local "+type(exc).__name__+" interrupted the handoff. Nothing will restart on its own."

def test_status(v,full=False):
    suite=v.get("testSuite")
    if not suite:
        return "No project tests yet. Iceblock prepares them when the project plan is ready."
    count=len(suite["cases"])
    label="File inventory" if suite["cases"][0].get("op")=="catalog" else str(count)+(
        " behavior and source checks" if any(c["kind"]=="structure" for c in suite["cases"]) else " example" if count==1 else " examples")
    lines=["**Iceblock · "+label+"**  \n"+suite["origin"]+" · "+" · ".join(suite["adapters"])]
    if full or v["phase"] in ("approval","objection"):
        for c in suite["cases"] if full else suite["cases"][:4]:
            lines.append("- "+c["id"]+" · "+c["file"]+" · "+c["label"]+" → "+trials.short(json.dumps(c["expect"],ensure_ascii=False),180))
            if full:lines.append("  Based on “"+c["basis"]+"”")
    for c in suite.get("obligations",[])[:30 if full else 3]:
        lines.append("- "+c["id"]+" · "+c["file"]+" · "+c["label"]+" · "+c["domain"]+" · "+", ".join(c["methods"]))
        if c.get("rule_examples"):
            lines.append("  "+str(len(c["rule_examples"]))+" extra input combinations use expected values from this rule.")
            if full:lines.extend("  - "+c["call"]+str(tuple(e["args"]))+" → "+str(e["expect"]) for e in c["rule_examples"])
    rows=[r for r in v.get("proof",[])+v.get("trialDrafts",[]) if r["round"]==v["round"] and r.get("examples")]
    if rows:
        if full:
            for r in sorted(rows,key=lambda x:x["examples"].get("measured",0)):
                report=r["examples"]
                lines.append("**"+r["stage"].capitalize()+" · "+r["role"]+"**  \n"+trials.summary(report))
                for check in report["checks"]:
                    lines.append("- "+check["id"]+" · "+check["status"]+" · "+trials.short(check.get("observed",check.get("reason","")),200))
                    if check["status"]!="TESTED" and "observed" in check:
                        lines.append("  "+check["reason"])
                    loaded=check.get("loaded")
                    if loaded:
                        observed=", ".join(loaded["paths"])+(" …" if len(loaded["paths"])<loaded["count"] else "")
                        lines.append("  Browser loaded "+str(loaded["count"])+" files · "+observed)
                lines.extend(verification.details(report))
        else:
            last=max(rows,key=lambda x:x["examples"].get("measured",0))
            lines.append(last["stage"].capitalize()+" · "+trials.summary(last["examples"]))
    if v.get("correction"):
        lines.append("Automatic draft correction · "+v["correction"]["outcome"]+" · "+", ".join(v["correction"]["reason"]))
    elif v.get("automaticRepair") and v["phase"] in ("approval","objection"):
        lines.append("One automatic correction may be used for a reproducible draft failure."+
           (" If unused, approving also allows one witnessed repair in the original workspace." if v.get("repairs")=="auto" and v["inplace"] else ""))
    if suite["limits"]:lines.append("**Coverage gaps**  \n"+"\n".join(suite["limits"][:20 if full else 2]))
    if full:
        profile=suite.get("profile")
        if profile:
            lines.append("**Selection**  \n"+str(profile["indexed"])+" indexed sources · "+str(profile["focus"])+" in focus · "+
                  str(profile["excluded"])+" entries excluded · "+str(profile["test_paths"])+" test-like paths · "+
                  str(profile["registered"])+" separately reviewed procedures")
            lines.append("File types · "+", ".join(k+" × "+str(n) for k,n in profile["extensions"].items()))
            if profile.get("browser_pages"):
                lines.append("Possible entry pages · "+", ".join(profile["browser_pages"]))
        lines.extend([trials.BOUNDARY,"Frozen cases · `"+suite["path"]+"`","SHA-256 · `"+suite["sha256"]+"`"])
    else:lines.append("Use `Frostbolt: tests` for checks, expected results and limitations.")
    return "\n".join(lines)

def status(view):
    if not view:
        return HELP
    v=view
    phase=v["phase"]
    if phase=="setup":
        return setup_flow.show(v)
    heading="**Frostbolt · "+("Paused before "+roles.LABELS.get(phase,phase) if v.get("paused")
             else roles.LABELS.get(phase,phase.replace("-"," ").capitalize()))+"**"
    lines=[heading,v["goal"]]
    if v.get("attention"):
        lines.append("**Needs attention**  \n"+v["attention"])
    if v.get("running") or v.get("paused"):
        lines.append("The right pane shows handoffs, evidence and live controls.")
    if v.get("whole") or len(v["files"])>3:
        lines.append("**Project**  \n"+str(len(v["files"]))+" indexed source files · "+
            str(v.get("media",0))+" media · "+str(sum(v.get("excluded",{}).values()))+" entries excluded")
    if v.get("features") or v.get("featureScope"):
        features=v.get("features") or [v["featureScope"]]
        lines.append("**Iceblock · "+str(len(features))+" reviewed procedures**  \n"+
            "  \n".join(b["id"]+" · "+b["behavior"] for b in features[:8])+
            ("  \nSee all procedures and exclusions in the pane." if len(features)>8 else ""))
    elif v.get("sourceOnly"):
        lines.append("Source only selected. Runtime tests are off for this project.")
    elif phase in {"approval","decision","findings"} and v["kind"]!="plan" and not v.get("setup",{}).get("checks"):
        lines.append("No previously registered Iceblock procedure matched this checkout and scope.")
    if v.get("procedure"):lines.append(v["procedure"]["summary"]+" Use `Frostbolt: procedure` for the checks and limits.")
    if v.get("testSuite"):lines.append(test_status(v))
    if phase in {"decision","findings","closed","hold"}:lines.append(setup_flow.stage_summary(v))
    if phase in {"approval","objection"}:
        lines+=["**Plan "+str(v["round"])+"**  \n"+v["plan"],"**Reviewer A**  \n"+v["challenge"],
                "**Wrong implementation to catch**  \n"+v["counterexample"],"**Check**  \n"+v["check"]+" "+project.COVERAGE]
        if v.get("alternative"): lines.append(v["alternative"]["reason"])
        if v.get("answer"): lines.append("**Clarification**  \n"+v["answer"])
        lines.append(("**Existing files will change in place**  \n" if v["inplace"] and v["kind"]=="change"
            else "**Scope**  \n")+v["project"]+"  \n"+list_names(v.get("tree") or v.get("targets") or v["files"]))
        if v.get("patterns"):lines.append("Matched "+str(len(v["targets"]))+" exact edit targets. Review the expanded list before approving.")
        if v.get("tree"):lines.append("Use this layout to prepare the private project and review a build plan. No build authorization is granted yet.")
    if phase=="question": lines.append(v.get("question","Answer the planner’s question."))
    if phase=="owner-build":
        lines.append("Edit only the named files in `"+v["project"]+"`, then submit for independent review.")
    if phase=="findings":lines.append(v.get("diagnosis",""))
    if v.get("result") and phase in {"decision","findings","closed"}:
        result=v["result"]
        native=result.get("claims",{}).get(project.CLAIM,{}).get("native","unknown")
        overall=result.get("overall","open")
        if overall=="clean" and v.get("reports") and v["reports"][-1].get("incomplete"):
            overall="open"
        lines+=["**Review · "+overall+"**  \nSource check "+native+
                " · Feature "+result.get("outcome","UNTESTED")+"  \n"+result.get("reason","")]
        if result.get("outcome")=="UNTESTED" and not v.get("procedure"):
            lines.append("There is no mapped behavior receipt here. Earlier results stay unchanged. A fresh automatic private run can prepare one for supported examples.")
        if v.get("reports"):
            report=v["reports"][-1]
            if report.get("source"):
                src=report["source"]
                lines.append("**Iceblock · source**  \n"+ice_summary(src)+" · "+src.get("reason",""))
                if report.get("features"):
                    lines.append("**Runtime results**  \n"+"  \n".join(("Snapshot · " if x.get("snapshot") else "")+x["feature"]+" · "+ice_summary(x)
                                for x in report["features"][:12]))
                if report.get("incomplete"):
                    lines.append("Review coverage is incomplete. Check the limits before deciding.")
            lines.extend(["**Specification**  \n"+report["specification"]["summary"],
                          "**Standards**  \n"+report["standards"]["summary"]])
            if result.get("violations"):lines.append("**Findings**  \n"+"\n".join(result["violations"]))
            lines.append("**Limits**  \n"+"\n".join(report["limits"]))
        if v.get("candidate"):lines.append("Candidate `"+v["candidate"][:16]+"`")
    if phase=="closed":
        lines.append(v.get("outcome","Closed")+" · No release or upload.")
        if v.get("exported"):lines.append("Saved in `"+v["exported"]+"`.")
    if v.get("choices"):
        def hint(c):
            suffix={"revise":" <complete revised goal>","answer":" <your answer>","diagnose":" <symptom>",
                    "repair":" "+v.get("witness","")}.get(c,"")
            return "- `Frostbolt: "+c+" "+v["code"]+suffix+"`"
        if "accept-gaps" in v["choices"]:
            lines.append("Accepting with gaps explicitly acknowledges the current findings and missing coverage.")
        if "repair" in v["choices"]:lines.append("One repair is available for witness `"+v["witness"]+"`, followed by fresh QA.")
        lines.append("**Your decision**  \n"+"\n".join(hint(c) for c in v["choices"]))
    return "\n\n".join(x for x in lines if x)

class Flow:
    def __init__(self,home,session,runner):
        self.home=home
        self.db=Store(home)
        self.session=session
        self.runner=runner
        self.core=self.view=self.s=None
        self.pause_after=False
        # Only the initiating command may delegate the next decision.
        self.pilot=self.formal_allowed=False
        self.guidance=""

    def save(self):
        if self.view is not None:
            self.db.save(self.session,self.view,self.s)

    def log(self,kind,actor,title,detail="",job=None):
        self.db.log(self.view["id"],kind,actor,title,detail,self.view.get("job","") if job is None else job)

    def connect(self):
        self.core=Coordinator(self.db.root,Path(self.s["path"]),self.s,self.save)
        project.verify_root(self.core.source)

    def sync(self,row):
        v=self.view
        require(row.get("phase") and "coordinator" in row,"Missing coordinator transition.")
        self.s["engine"]=row
        self.s.pop("claiming",None)
        self.s.pop("changing",None)
        v.pop("handoff",None)
        v.update(phase=row["phase"],round=row["round"],goal=row["goal"],job="",running=False,
            paused=False,choices=[],attention="",code=secrets.token_hex(4))
        for field in ("candidate","result","question","diagnosis","revision","plan_sha256"):
            if field in row:
                v[field]=row[field]
        if row["phase"]=="research":qa.rebind(v,self.s)
        if row.get("reason") and row["phase"]=="hold":
            v["attention"]=row["reason"]
        choices=list(row.get("choices",[]))
        if v["kind"] in ("qa","diagnose") and "revise" in choices:
            # A read-only assignment must never become an editable one through a revision.
            choices.remove("revise")
        if "accept" in choices and (row["result"].get("overall")!="clean" or (v.get("reports") and v["reports"][-1].get("incomplete"))):
            choices[choices.index("accept")]="accept-gaps"
        if v.get("designTree") and v.get("tree") and "accept-plan" in choices:
            choices[choices.index("accept-plan")]="use-tree"
        if "repair" in choices:
            info=qa.witness(v)
            if info:
                v["repairClaim"],v["witness"],self.s["witnessData"]=info
            else:choices.remove("repair")
        if "retest" in choices and row.get("invalid"):
            choices[choices.index("retest")]="reconcile-qa"
        if row["phase"]=="owner-build":
            choices=["submit","stop"]
        if row["coordinator"]=="dispatch":
            v["paused"]=True
            choices=["continue","stop"]
        if row["coordinator"] in ("reconcile","wait","attach"):
            choices=["recover"]
            v["attention"]="Confirm that the previous worker has stopped. No replacement will start automatically."
        v["choices"]=choices
        self.save()

    def start(self,text,*,outline=None):
        if outline is None:
            folder=re.fullmatch(r"(?i)(?:qa|verify)\s+((?:/|~/)[^\r\n]+)",text)
            if folder:
                text="qa Check this project against its stated behavior, run appropriate tests and explain any uncovered risks.\nCopy from: "+folder[1]
            opt=project.parse_start(text)
        else:
            opt=dict(goal=outline["goal"],form="project",files=project.validate_tree(outline["tree"]),
                kind="change",existing=None,full=False,add=[],inplace=False,tree=False,feature=None,
                markers=outline["markers"],each=outline.get("each",False),unclear=False,manual=outline["mode"]=="manual",
                pilot=self.pilot and outline.get("autopilot",False),repairs=outline.get("repairs","draft"),
                testing="source" if outline.get("sourceOnly") else "auto")
        self.pilot=bool(opt.get("pilot") and not opt["inplace"] and not opt["manual"] and opt.get("testing")=="auto")
        run=secrets.token_hex(12)
        opt["compileProcedure"]=bool(assist.available(self) and procedures.eligible(opt))
        data=project.create(self.db.root,run,opt)
        self.s=dict(data,requested=opt["markers"],answer="",auth={})
        self.connect()
        previous=self.core.call("recover")
        require(not previous["global_busy"],"A Frostbolt worker still holds the slot. Return to its chat to finish or recover it.")
        options=qa.prepare(self.core,opt,self.s)
        self.view=v=dict(id=run,goal=opt["goal"],form=opt["form"],kind=opt["kind"],round=1,phase="starting",
            project=data["path"],files=opt["files"],inplace=opt["inplace"],whole=data["whole"],
            excluded=data["excluded"],media=len(data["media"]),fileBytes=data["fileBytes"],
            added=data["newFiles"],designTree=opt.get("tree",False),each=opt.get("each",False),**options,
            mode="manual" if opt["manual"] else "auto",created=now(),job="",choices=[],proof=[],reports=[],diff=[],
            autopilot=self.pilot,delegated=[],repairs=opt.get("repairs","draft"),trialDrafts=[],
            automaticRepair=bool(opt["kind"]=="change" and opt.get("repairs")!="manual" and not options["sourceOnly"] and not opt["manual"]),
            workers=[],plans=[],code=secrets.token_hex(4),attention="",running=True,paused=False)
        self.s["authorizedRepairs"]=v["repairs"]
        setup_flow.init(v,self.s)
        if outline:
            self.s["outline"]=outline["plan"]
            self.s["layoutReview"]={k:outline[k] for k in ("challenge","counterexample") if outline.get(k)}
            v["outlineRun"]=outline["id"]
        flags=["--via","chat","--goal="+v["goal"],"--scope",self.s["scope"],"--kind",opt["kind"]]
        if opt["unclear"]: flags+=["--unclear"]
        try:
            if opt["kind"]=="qa":
                goal="Inspect the selected versions against the requested behavior and report gaps."
                if opt.get("compileProcedure"):
                    # Direct QA freezes the proposal at begin. Consult a read-only
                    # test designer first, under the same exclusive profile lock.
                    self.s["startingQA"]=True
                    self.s["active"]=dict(job=secrets.token_hex(24),pid=os.getpid(),launched=False,attached=False,terminal=False)
                    assist.design(self,[],goal,opt["markers"])
                    self.s.pop("active",None)
                    # A pause freezes this read-only plan but dispatches no worker until Continue.
                flags+=["--proposal",project.propose(v,self.s,goal,opt["markers"])]
            row=self.core.call("begin",*flags)
            self.s.pop("startingQA",None)
        except Exception as exc:
            if self.s.get("startingQA") and not self.s.get("task"):
                if assist.unconfirmed(self.s.get("active",{})):
                    v.update(choices=["recover"],running=False,job="",attention="Confirm the read-only designer stopped before recovery.")
                    self.save()
                else:self.failure(exc)
            raise
        self.sync(row)
        self.log("owner","You","Started "+opt["kind"],v["goal"])
        if self.pilot:
            self.log("owner","You","Private Autopilot requested","Proceed after an unblocked plan review. Leave acceptance and export to me.")
        self.log("files","Frostbolt","Indexed "+str(len(v["files"]))+" source files",
            str(v["media"])+" preserved media · "+str(sum(v["excluded"].values()))+" entries excluded")
        if v["kind"]!="plan":
            self.log("evidence","Iceblock","Found "+str(len(v["features"]))+" applicable procedures",
                "Built-in procedures are private to this run. Existing checkout permissions stay unchanged.")
        return row

    def observe(self,job,role,stage):
        item=project.observation(self.core,self.view,self.s,job,role,stage)
        self.log("evidence",roles.LABELS.get(role,"You"),stage.capitalize()+" · "+item["result"],
                 item["detail"],job)
        qa.source(self,item)
        trials.run(self,item)
        if stage=="baseline" or role=="review":setup_flow.run(self,item)
        if stage=="baseline" and self.s.get("bindings"):
            item["features"]=qa.runtime(self,job,baseline=True)
        self.save()
        return item

    def ready(self,job,assignment):
        role=assignment["role"]
        if role in ("build","repair"):
            assigned=assignment["inputs"]["scope"]["changes"]
            require(self.view["kind"]=="change" and assigned and
                    set(assigned)<={"source/"+name for name in self.view["files"]},
                    "The assigned change list is empty or exceeds your approved file scope.")
            reviewed=set(self.s.get("approvedTargets",self.view["files"]))
            self.s["write_scope"]=[n for n in assigned if n[7:] in reviewed]
            require(self.s["write_scope"],"No approved target matches this assignment.")
            qa.verify(self.core,self.s)
            row=self.observe(job,role,"baseline")
            require(row["checks"][0]["result"]=="fail" or self.view.get("alternative") or role=="repair",
                    "The baseline already passes and there is no reviewed exception. Revise the plan before editing.")
        if role=="review":
            self.observe(job,role,"candidate")
            qa.runtime(self,job)
        if role=="diagnose" and self.view["kind"]=="diagnose" and not self.s.get("proposal"):
            project.snapshot(self.view,self.s)
            item=dict(job=job,stage="diagnosis",role=role,round=self.view["round"],artifact={},
                      count=len(self.view["files"]),result="not run",detail="Direct diagnosis")
            self.view["proof"].append(item)
            source=qa.source(self,item)
            trials.run(self,item)
            item.update(result=source["outcome"],detail=source["reason"])
            setup_flow.run(self,item)
            item["features"]=qa.runtime(self,job)
        packet=roles.packet(self,assignment,job)
        if self.guidance:
            self.log("control","You","Included guidance with this assignment",self.guidance,job)
            self.guidance=""
        return packet

    def handle_controls(self,job,steer,cancel,timing=None):
        for ctrl in self.db.pending(self.view["id"],job):
            seq,op=ctrl["seq"],ctrl["op"]
            answer="applied"
            if op=="steer":
                ok=steer(seq,ctrl["message"])
                answer="sent" if ok else "refused"
            elif op in ("extend","now"):
                answer="applied" if timing and timing(op) else "refused"
            elif op=="pause":
                self.pause_after=True
            elif op=="stop":
                cancel()
                self.pause_after=True
            elif op in ("manual","auto"):
                self.view["mode"]=op
                self.pause_after=(op=="manual")
            self.db.ack(self.view["id"],job,seq,answer)
            self.save()


    def attach(self,worker,ident,model,provider):
        job=worker["job"]
        require(ident and ident not in {x.get("host") for x in self.view["workers"][:-1]},
                "Hermes produced a reused worker identity. Hold for independent review.")
        row=self.core.call("launch","--state","attached","--worker",ident)
        require(row.get("coordinator")=="wait" and row.get("worker")==ident,
                "The assignment could not be bound to this worker.")
        worker.update(host=ident,model=model,provider=provider,status="working")
        self.s["active"].update(attached=True,host=ident)
        self.log("handoff",worker["label"],"Started a fresh worker",ident+" · "+(model or "Hermes default"),job)
        self.save()

    def failure(self,exc):
        reason=safe_reason(exc)
        v=self.view
        active=self.s.get("active",{})
        job=active.get("job","")
        rec=next((w for w in reversed(v["workers"]) if w["job"]==job),None)
        if assist.unconfirmed(active):
            active.update(terminal=False,launched=True)
        row=None
        if active and not active.get("terminal") and active.get("launched"):
            try:
                self.core.call("launch","--state","interrupted" if active.get("attached") else "uncertain",
                               "--note=The plugin did not receive a terminal acknowledgement from Hermes.")
            except Exception:
                pass
        if active and (active.get("terminal") or not active.get("launched")):
            try:
                current=self.core.call("status")
                if current.get("assignment")!=job:
                    row=current
                elif active.get("attached") and current.get("state")=="attached":
                    row=self.core.call("finish","--worker",active["host"],"--result","blocked","--note="+reason[:1500])
                elif not active.get("launched"):
                    row=self.core.call("launch","--state","rejected","--note=Pre-launch checks failed. No child was started.")
                else:
                    row=self.core.call("reconcile","--state","stopped","--assignment",job,"--note=Hermes confirmed terminal state.")
            except Exception:
                try:
                    row=self.core.call("status")
                    if row.get("assignment")==job:
                        row=self.core.call("reconcile","--state","stopped","--assignment",job,
                            "--note=Verified worker termination. Keep earlier artifacts for inspection.")
                except Exception:
                    row=None
        if rec:
            rec.update(status="stopped" if rec.get("terminal") in ("CANCELLED","INTERRUPTED") else "held",
                       ended=now(),note=reason)
        if row and row.get("assignment")!=job:
            self.s.pop("active",None)
            self.sync(row)
        elif self.s.get("task"):
            v.update(choices=["recover"],code=secrets.token_hex(4))
        else:
            v.update(phase="closed",outcome="Could not start",choices=[])
        v.update(running=False,job="",attention=reason)
        self.log("hold","Frostbolt","Handoff stopped",reason,job)
        self.save()
        if job:
            self.db.expire(v["id"],job)

    def dispatch(self,row):
        v=self.view
        for _ in range(8):
            if self.pause_after or row.get("coordinator")!="dispatch":
                break
            role=row["phase"]
            require(role in roles.LABELS,"The installed workflow returned an unknown stage.")
            if setup_flow.guard(self,row):return
            if role=="repair":
                project.freeze_original(self.s,project.snapshot(v,self.s))
            # No host can launch before active is saved. Mark the gap on both
            # sides of the coordinator's reservation so a crash remains recoverable.
            self.s["claiming"]={"phase":role,"round":v["round"],"task":self.s["task"]}
            v.update(running=True,paused=False,choices=[],job="")
            self.save()
            claim=self.core.call("claim")
            if not claim.get("job"):
                self.sync(claim)
                break
            job,assignment=claim["job"],claim["assignment"]
            self.s.pop("claiming",None)
            self.s["active"]=dict(job=job,pid=os.getpid(),launched=False,attached=False,terminal=False)
            worker=dict(job=job,role=role,label=roles.LABELS[role],round=v["round"],started=now(),
                        status="reserved",duty=assignment["duty"],guide=assignment.get("skill"))
            v.update(phase=role,job=job,running=True,paused=False,attention="",choices=[])
            self.save()
            try:
                require(assignment["role"]==role,"The released assignment does not match the next step.")
                if role in ("review","diagnose") and v["kind"] in ("qa","diagnose") and not v.get("testSuite"):
                    assist.design(self,[],v.get("plan") or v["goal"],v.get("markers") or self.s["requested"])
                    require(not self.pause_after,"You paused after test design. The read-only review was held.")
                v["workers"].append(worker)
                self.save()
                summary=self.runner.run(self,assignment,worker)
                active=self.s["active"]
                require(active.get("terminal") and active.get("attached") and worker.get("terminal")=="SUCCEEDED",
                        "Hermes has not confirmed successful worker termination.")
                v.update(job="",running=True)
                self.save()
                # Do not lose an owner stop or hold that arrived as the host completed.
                def late_stop():
                    raise Refused("You stopped this handoff. No further worker will start.")
                self.handle_controls(job,lambda *_:False,late_stop)
                row,note=roles.finish(self,role,job,worker["host"],summary)
                self.s.pop("active",None)
                worker.update(ended=now(),status="done",note=note)
                self.log("worker",worker["label"],"Returned assignment",note,job)
                self.sync(row)
                self.db.expire(v["id"],job)
                if role=="design":
                    if v.get("testPlanRead") is False:
                        self.pilot=False
                        v["attention"]="The reviewer did not receive every page of the test plan. Inspect the examples before deciding."
                    v["plans"].append(dict(round=v["round"],goal=v["goal"],plan=v["plan"],
                        challenge=v["challenge"],counterexample=v["counterexample"],check=v["check"],
                        revision=v.get("revision"),blocked=row["phase"]=="objection",testSuite=v.get("testSuite"),procedure=v.get("procedure")))
                self.save()
            except Exception as exc:
                self.failure(exc)
                return
            if self.pause_after or v["mode"]=="manual":
                if "approve" not in v.get("delegated",[]):v["autopilot"]=False
                self.pilot=self.formal_allowed=False
                break
            if role=="design" and self.can_replan():
                self.action("revise",v["code"],v["goal"],automatic=True)
                return
            if (role=="design" and self.pilot and v["phase"]=="approval" and v["autopilot"]
                    and not v["inplace"] and not v["plans"][-1]["blocked"]):
                op="use-tree" if v["designTree"] else "approve"
                if op in v["choices"] and (op=="use-tree" or self.s.get("suite")):
                    self.action(op,v["code"],"",automatic=True)
                    return
            if (role=="review" and self.formal_allowed and "repair" in v["choices"] and
                    not self.s.get("correctionUsed") and v.get("witness")):
                self.action("repair",v["code"],v["witness"],automatic=True)
                return
        if v.get("choices"):
            if v.get("autopilot") and "approve" not in v.get("delegated",[]):
                v["autopilot"]=False
            self.log("decision","Frostbolt","Waiting for you" if not v["paused"] else "Paused before the next handoff",
                v.get("attention") or v["phase"])
        self.save()

    def recover(self):
        v,s=self.view,self.s
        active=s.get("active",{})
        if s.get("startingQA") and not s.get("task"):
            if assist.unconfirmed(active):
                try:os.kill(active["pid"],0)
                except ProcessLookupError:pass
                else:raise Refused("The test designer may still be active. Close its original host before recovery.")
            s.pop("active",None)
            s.pop("startingQA",None)
            v.update(phase="closed",job="",running=False,choices=[],attention="",outcome="Interrupted before private QA")
            self.save()
            return
        self.core.call("recover")
        current=self.core.call("status")
        pending=s.get("claiming")
        if current.get("assignment") and not active and pending:
            require(pending==dict(task=current["id"],phase=current["phase"],round=current["round"])
                    and current.get("state")=="reserved" and not current.get("worker"),
                    "The pending reservation cannot be verified. Do not start a replacement.")
            current=self.core.call("reconcile","--state","rejected","--assignment",current["assignment"],
                "--note=The owner recovered an unlaunched reservation before the host handoff.")
        if current.get("assignment"):
            require(current["assignment"]==active.get("job"),"The occupied assignment does not match the local handoff.")
            stopped=not assist.unconfirmed(active) and (active.get("terminal") or not active.get("launched"))
            pid=active.get("pid")
            if pid and not stopped:
                try:
                    os.kill(pid,0)
                except ProcessLookupError:
                    stopped=True
                except PermissionError:
                    pass
            require(stopped,"The original host may still own a worker. Wait for it to stop, then close that host before recovery.")
            current=self.core.call("reconcile","--state","stopped","--assignment",active["job"],
                         "--note=Owner requested recovery after verified local worker termination.")
            if v["workers"]:
                affected={active["job"],(active.get("consult") or {}).get("job")}
                for worker in v["workers"]:
                    if worker["job"] in affected:
                        worker.update(status="stopped",ended=now(),note="Recovered after the original host stopped.")
        elif active.get("job") and v.get("workers"):
            w=v["workers"][-1]
            if w.get("job")==active["job"]:
                w.update(status="held",ended=now(),note="Recovered the last committed handoff. Inspect its evidence.")
            report=s.pop("pending_report",None)
            if report and current.get("result") and current["phase"]=="decision" and report.get("job")==active["job"]:
                report["outcome"]=current["result"]
                if not any(r["job"]==report["job"] for r in v["reports"]):
                    s["reviewSeal"]=trials.digest(report)
                    v["reports"].append(report)
        if active.get("job"):
            self.db.expire(v["id"],active["job"])
            if active.get("consult"):self.db.expire(v["id"],active["consult"]["job"])
        s.pop("active",None)
        v["autopilot"]=False
        self.log("hold","You","Recovered the recorded boundary","No action was replayed.")
        self.sync(current)

    def can_replan(self):
        """Only one unbuilt, automatic, new private project can revisit a test objection."""
        v,s=self.view,self.s
        return bool(self.pilot and v.get("autopilot") and v.get("phase")=="objection"
            and v.get("mode")=="auto" and not self.pause_after and not v.get("inplace")
            and v.get("kind")=="change" and v.get("form")!="files" and not v.get("designTree")
            and not v.get("sourceOnly") and not v.get("proof") and not v.get("trialDrafts")
            and v.get("round")==1 and "revise" in v.get("choices",[]) and len(v["goal"])<=1500
            and s.get("testOnlyObjection") and not s.get("reviewFeedback") and not s.get("answer")
            and v.get("testPlanRead") and v.get("plans") and v["plans"][-1]["blocked"]
            and v.get("goal")==s.get("engine",{}).get("goal") and s.get("suite")
            and set(v["files"])==set(s.get("newFiles",[]))==set(v.get("targets",[])))

    def action(self,op,code,note,*,automatic=False):
        v,s=self.view,self.s
        if automatic:
            require(not self.pause_after and v["mode"]=="auto" and
                ((op in ("approve","use-tree") and self.pilot and v["autopilot"] and not v["inplace"])
                or (op=="revise" and self.can_replan() and note==v["goal"])
                or (op=="repair" and self.formal_allowed and v["inplace"] and not s.get("correctionUsed")
                    and v.get("repairs")==s.get("authorizedRepairs")=="auto")),
                "This decision needs your approval.")
            if op=="repair":self.formal_allowed=False
            elif op=="approve":self.pilot=False
        require(code and secrets.compare_digest(code.encode(),v["code"].encode()),
                "The decision code is missing or out of date. Use the current action below or refresh the pane.")
        if v["phase"]=="setup" or op in setup_flow.COMMANDS:
            require(not automatic,"A worker cannot approve project tests.")
            return setup_flow.decide(self,op,code,note)
        if op in ("auto","manual"):
            require(v["phase"]!="closed","Start a new project first.")
            v["mode"]=op
            self.log("owner","You","Handoffs set to "+op)
            self.save()
            return
        require(op in v["choices"] or op=="recover" and (v["running"] or s.get("active") or s.get("claiming") or s.get("changing")),
                "That action is unavailable for this revision. No change was made.")
        if op=="recover":
            self.recover()
            return
        if op=="export":
            qa.verify_source(v,s)
            qa.verify_examples(self.core,s)
            v.update(exported=project.export(v,s),choices=[],attention="")
            self.save()
            return
        if op in ("answer","revise","diagnose"):
            require(0<len(note.strip())<=1500,"Include the requested details in up to 1,500 characters.")
        elif op=="continue":
            require(len(note)<=1200 and "\0" not in note,"Use up to 1,200 characters for next-worker guidance.")
            self.guidance=note.strip()
        elif op!="repair":
            require(not note,"This decision accepts no added instructions. Use Revise to change the plan.")
        current=self.core.call("status")
        require(current["phase"]==v["phase"] and current["round"]==v["round"],
                "The recorded revision has moved. Use the recovery action to refresh it.")
        if op in ("accept","accept-gaps","approve","owner-build","accept-plan","use-tree","repair","retest"):
            project.snapshot(v,s)
        if op in ("accept","accept-gaps","approve","owner-build","repair"):
            qa.verify_source(v,s)
            qa.verify(self.core,s)
            if op in ("accept","accept-gaps","repair"):
                qa.verify_examples(self.core,s)
                if s.get("suite"):
                    last=v["reports"][-1] if v["reports"] else {}
                    tested=last.get("examples") or {}
                    require(tested.get("subject")==trials.digest(s["stamp"]) and last.get("round")==v["round"]
                        and tested.get("suite")==s["suite"]["sha256"] and last.get("job")==tested.get("job"),
                        "The generated checks belong to another version. Request fresh QA.")
        if op=="continue":
            require(current["coordinator"]=="dispatch","There is no pending handoff.")
            self.log("owner","You","Continued to "+roles.LABELS[current["phase"]])
            self.dispatch(current)
            return
        opts=[]
        verb=op
        if op=="use-tree":
            require(v.get("designTree") and v.get("tree")==s.get("frozenTree") and v["kind"]=="plan"
                    and current.get("plan_sha256")==s["planDigest"] and "accept-plan" in current["choices"],
                    "The planned paths changed. Request a fresh plan.")
            project.validate_tree(v["tree"])
            verb="accept-plan"
        if op=="accept":
            require(current.get("result",{}).get("overall")=="clean" and not
                    (v["reports"] and v["reports"][-1].get("incomplete")),
                    "Review the disclosed gaps and use the current decision.")
        if op=="accept-gaps":
            require(current.get("risks") and current["risks"]==s["engine"].get("risks"),
                    "The risk record changed. Obtain fresh QA.")
            verb="accept"
            opts=["--risks",current["risks"]]
        if op=="revise":
            if automatic:
                project.snapshot(v,s)
                qa.verify_source(v,s)
                qa.verify(self.core,s)
            path=project.save(Path(s["review"])/("revision-"+secrets.token_hex(8)+".json"),
                dict(goal=note,replace={}))
            opts=["--revision",path]
        if op=="repair":
            require(note and note==v.get("witness"),"Authorize the exact reviewed witness for a single repair.")
            opts=["--claim",v.get("repairClaim",project.CLAIM),"--case",note]
            s["repairBasisJob"]=v["reports"][-1]["job"]
            s["repair"]=s.get("witnessData") or v["result"].get("witness") or {"id":note}
        if op=="reconcile-qa":
            verb="retest"
            opts=["--reconcile"]
        reference=note or ("Owner selected "+op+" in the current Hermes chat for revision "+str(v["round"])+".")
        if automatic:
            reference="Owner delegated "+op+" for this reviewed revision in the original Hermes request."
            if op=="repair":reference+=" Witness "+note
            if op=="revise":reference="Private Autopilot requested one new plan for a testing objection. Same objective and scope. An independent review is required before build."
        if op=="submit":
            assignment=current["submission"]
            edits=project.differences(s,project.snapshot(v,s,False))
            require(edits,"No changes yet. Edit the named files before submitting for QA.")
            require({d["name"] for d in edits}<=set(s.get("approvedTargets",v["files"])),
                    "Owner changes exceeded the plan. Restore those paths before submitting for QA.")
            self.observe(assignment,"owner","candidate")
            path=project.build_report(v,s,assignment)
        # Save the instruction boundary, never the executable decision text.
        s["changing"]=op
        v.update(running=True,paused=False,choices=[])
        self.save()
        if op=="stop" and not current.get("choices"):
            result=self.core.call("cancel","--note="+reference)
        elif op=="submit":
            result=self.core.call("submit","--report",path)
        else:
            result=self.core.call("decide",verb,"--note="+reference,*opts)
        if automatic:
            v.setdefault("delegated",[]).append(op)
            self.log("decision","Frostbolt","Delegated decision · "+op,reference)
            if op=="repair":s["correctionUsed"]=True
        else:self.log("owner","You","Decision · "+op,note)
        if op=="approve" and not automatic:
            self.formal_allowed=bool(v["inplace"] and v.get("repairs")==s.get("authorizedRepairs")=="auto"
                and not v.get("sourceOnly") and v["mode"]=="auto" and not self.pause_after)
        if op=="answer" and result["phase"]=="research":
            s["answer"]=(s.get("answer","")+"\n"+v.get("question","")+"\n"+note).strip()
            v["answer"]=s["answer"]
        if op=="revise" and result["phase"] not in ("hold","closed"):
            s.update(stamp=project.digests(project.snapshot(v,s,False)),answer="")
            v.update(plan="",check="",markers=[],answer="",challenge="",counterexample="",diff=[])
            if automatic:
                prior=v["plans"][-1]
                s["reviewFeedback"]=dict(review=prior["challenge"],counterexample=prior["counterexample"])
                # Keep the verified reference only for this unbuilt run. No
                # earlier project, measurement or candidate can seed a design.
                s["priorTestPlan"]=s["suite"]
                v.update(autopilot=True,trialDrafts=[])
            else:
                s.pop("reviewFeedback",None)
                s.pop("priorTestPlan",None)
                v.update(autopilot=False,trialDrafts=[],delegated=[])
            s.pop("testOnlyObjection",None)
            v.pop("testPlanRead",None)
            v.pop("testSuite",None)
            v.pop("correction",None)
            procedures.reset(v,s)
            s.pop("suite",None)
            s.pop("correctionUsed",None)
            s.pop("activeTests",None)
            setup_flow.init(v,s)
            v.pop("targets",None)
            v.pop("patterns",None)
            v.pop("tree",None)
            v.pop("draftCheck",None)
            s.pop("frozenTree",None)
            for oldkey in ("repairBasisJob","repair","witnessData","approvedTargets","planDigest","planDoc","proposal","featureResults","current_ice","runtimeBaseline","receipts"):
                s.pop(oldkey,None)
            for k in ("candidate","result","diagnosis","revision","witness","plan_sha256"):
                v.pop(k,None)
        if result["phase"]=="closed":
            v["outcome"]={"accept-plan":"Plan accepted","use-tree":"File tree selected","stop":"Stopped","accept":"Accepted",
                          "accept-gaps":"Accepted with the disclosed gaps"}.get(op,"Closed")
        self.sync(result)
        if op=="use-tree" and result["phase"]=="closed":
            self.log("decision","Frostbolt" if automatic else "You","Selected the private project layout",
                     str(len(v["tree"]))+" paths. The build plan still needs review.")
            row=self.start("",outline=v)
            self.dispatch(row)
            return
        if op=="owner-build" and result["phase"]=="owner-build":
            try:
                self.observe(result["submission"],"owner","baseline")
            except Exception as e:
                v.update(attention=safe_reason(e),choices=["stop"])
                self.save()
            return
        if result["phase"]=="closed" and verb=="accept" and v["kind"]=="change":
            try:
                v["exported"]=project.export(v,s)
                self.log("files","Frostbolt","Saved accepted files",v["exported"])
            except Exception as exc:
                v.update(attention=safe_reason(exc),choices=["export"])
            self.save()
        if result["coordinator"]=="dispatch":
            self.dispatch(result)


    def invitation(self):
        v,s=self.view,self.s
        require(v and v["phase"] in TRANSFERABLE and not v["running"] and not s.get("active"),
                "Wait for a planning pause or owner decision. Keep changes and recovery in this chat.")
        project.snapshot(v,s)
        offer=self.core.call("handoff","--prompt")
        require(offer.get("eligible") and offer.get("checkpoint"),offer.get("reason") or "This step cannot move.")
        require(offer["id"]==s["task"] and offer["generation"]==s["auth"]["generation"],
                "The current coordinator has changed. Keep the project in this chat.")
        return "resume "+v["id"]+" "+str(offer["generation"])+" "+offer["checkpoint"]

    def offer(self,code):
        require(self.view and (not code or code==self.view["code"]),"Use the current project in its original chat.")
        self.connect()
        self.view["handoff"]=self.invitation()
        self.log("owner","You","Prepared a continuation","This conversation remains in charge until you send the command in a fresh local chat.")
        self.save()
        return ("**Continue in another chat**  \nCopy this one line into a fresh chat with the default local Hermes agent. The original decision stays here until the move succeeds.\n\n"
                "```text\nFrostbolt: "+self.view["handoff"]+"\n```\n\nNo worker will start. Old decision codes expire after the move.")

    def receive(self,text):
        m=re.fullmatch(r"(?i)resume ([a-f0-9]{24}) ([1-9][0-9]{0,8}) ([a-f0-9]{64})",text)
        require(m,"Use the complete continuation from the original Frostbolt project.")
        run,generation,checkpoint=m.groups()
        origin=self.db.offered(self.session,run,text)
        prior=type(self)(self.home,origin,self.runner)
        prior.view,prior.s=self.db.load(origin)
        prior.connect()
        require(not prior.core.call("recover")["global_busy"],"A worker is still active. Keep the original chat.")
        require(prior.invitation()==text,"The project moved past that checkpoint. Ask for a new handoff.")
        row=prior.core.call("transfer","--generation",generation,"--checkpoint",checkpoint,"--via","chat",
            "--owner-handoff","--note=The owner explicitly requested a chat transfer at this reviewed checkpoint.")
        require(row.get("generation")==int(generation)+1 and row["phase"]==prior.view["phase"],
                "The transfer needs attention in the original conversation.")
        prior.s.pop("activeTests",None)
        prior.s["projectTests"]={}
        prior.sync(row)
        prior.db.transfer(origin,self.session,run,prior.view["code"])
        self.view,self.s=prior.view,prior.s
        self.log("owner","You","Moved this project to a fresh chat","The old decision expired. No prior action was replayed.")
        return "**Frostbolt · Moved to this chat**\n\n"+status(self.view)

    def command(self,text):
        self.pilot=self.formal_allowed=self.pause_after=False
        text=text.strip()
        if text.lower() in ("","help","?"):
            return HELP
        if text.lower() in ("demo","demo repair"):
            repair=text.lower()=="demo repair"
            with exclusive(self.db.root):
                engine=Coordinator(self.db.root,self.db.root,{},lambda:None)
                output=engine.process("frostbolt/bin/frostbolt",["demo"]+(["--repair"] if repair else []),timeout=180)
                require(output.returncode==(0 if repair else 1) and ("TESTED" if repair else "VIOLATION") in output.stdout,
                        "The disposable CSV practice did not finish. No live task was changed.")
                return "**Frostbolt · disposable CSV practice**  \n\n```text\n"+output.stdout.strip()+"\n```"+(
                    "" if repair else "\n\nUse `Frostbolt: demo repair` to see a separate one-repair exercise.")
        if text.lower() in ("tools","doctor","bench") or text.split()[0].lower()=="metrics":
            args=text.split()
            if args[0].lower()=="metrics" and len(args)!=3:
                return "Use `Frostbolt: metrics <run> <seal>` from an Iceblock benchmark."
            with exclusive(self.db.root):
                return verification.diagnostics(self.db.root,text.lower()=="bench",args[1:] or None)
        if text.lower() in ("proof","proofs"):
            return verification.show(self.db.snapshot(self.session)["run"])
        if text.lower() in ("setup","verification","checks"):
            return setup_flow.show(self.db.snapshot(self.session)["run"],full=True)
        if text.lower() in ("procedure","procedures"):
            return procedures.describe(self.db.snapshot(self.session)["run"])
        if text.lower()=="tests":
            view=self.db.snapshot(self.session)["run"]
            if not view:return HELP
            return test_status(view,True)+"\n\n"+setup_flow.stage_summary(view)
        if text.lower() in ("status","show"):
            view=self.db.snapshot(self.session)["run"]
            return status(view)
        first,_,rest=text.partition(" ")
        op=first.lower()
        code,_,note=rest.strip().partition(" ")
        if op in ("pause","steer"):
            view,_=self.db.load(self.session)
            require(view and view["job"],"No worker is running. Use Revise at a decision.")
            self.db.control(self.session,view["id"],view["job"],op,rest if op=="steer" else "")
            return "Request queued for the current worker. Check pickup in Activity."
        try:
            with exclusive(self.db.root):
                self.view,self.s=self.db.load(self.session)
                v=self.view
                if op in ice_setup.ACTIONS:return ice_setup.handle(self,text)
                if op=="handoff":
                    require(not note,"Use Frostbolt: handoff in the original project chat.")
                    return self.offer(code)
                if op=="resume":return self.receive(text)
                iscmd=op in DECISIONS and not (op=="diagnose" and (not v or v["phase"]=="closed")
                                              and not re.fullmatch("[a-f0-9]{8}",code))
                # Check before any decision that could dispatch work, under the
                # same profile lock as launch. Non-launching actions stay usable.
                if not iscmd or op not in {"recover","stop","manual","auto","export",
                                           "accept","accept-gaps","accept-plan","owner-build"}:
                    require(not self.db.pending_qa_designer(),
                            "A QA designer still holds the worker slot. Check recovery in its original chat.")
                if iscmd:
                    require(v,"There is no project in this conversation. Start with Frostbolt: followed by your goal.")
                    self.connect()
                    self.action(op,code,note.strip())
                else:
                    require(not v or v["phase"]=="closed","This chat already has a project. Use Revise, stop it, or start another chat.")
                    row=self.start(text)
                    self.dispatch(row)
                return status(self.view)
        except Exception as e:
            reason=safe_reason(e)
            # Never grant approval from a partially processed chat command.
            return "**Frostbolt paused**  \n"+reason+("\n\n"+status(self.view) if self.view and self.view.get("choices") else "")
