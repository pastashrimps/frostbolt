"""Independent property and proof results attached to an Iceblock test receipt.

Keep three questions separate: did finite examples work, is the mathematical
statement established, and how well does the translation represent the code?
"""
from __future__ import annotations

from pathlib import Path
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import tempfile
from . import contracts, proof_tools, workspace
from .store import Refused, require, encode, VERSION
from .kit import BASE, sha

VERSIONS={"Hypothesis":"6.177.1","Z3":"5.4.1","Lean":"4.37.1"}
BOUNDARY=("VERIFIED applies only to the named theorem or translated integer expression. "
          "Input examples establish TESTED only. Inspect the domain, assumptions and code separately.")


def planned(suite):
    """Keep every input and answer visible without repeating the schema 64 times."""
    rows=suite["cases"]
    if len(rows)>12 and all(r.get("call") for r in rows):
        common={k:v for k,v in rows[0].items() if k in ("file","call","kind","signature")}
        if all({k:v for k,v in r.items() if k not in ("id","args","expect","basis","label")}==common for r in rows):
            quotes=list(dict.fromkeys(row["basis"] for row in rows))
            table=[dict(id=r["id"],quote=quotes.index(r["basis"])+1,args=r["args"],expect=r["expect"]) for r in rows]
            rows=[dict(**common,quotes={str(i):q for i,q in enumerate(quotes,1)},cases=table)]
    elif len(rows)>12 and all(r["kind"]=="web" for r in rows):
        # The short UI label is only a repeat of the complete actions.
        rows=[{k:v for k,v in r.items() if k!="label"} for r in rows]
    elif len(rows)>8 and any(r.get("derived") for r in rows):
        # Keep the exact inputs, property constraints, origin and answers.
        # Repeated display labels and full-sentence citations can dominate a
        # mixed project. Intern long quotes without losing their provenance.
        quotes=list(dict.fromkeys(c["basis"] for c in rows))
        index={phrase:i+1 for i,phrase in enumerate(quotes)}
        packed=[{**{k:v for k,v in c.items() if k not in ("label","basis")}, "quote":index[c["basis"]]} for c in rows]
        compact=[dict(quotes={str(i+1):phrase for i,phrase in enumerate(quotes)},cases=packed)]
        if len(encode(compact))<len(encode(rows)):
            rows=compact
    return [*rows,*suite.get("obligations",[])]


def records(view, suite, rules):
    """Recheck actual counterexamples from earlier, sealed stages of this same suite."""
    mapping={x["id"]:dict(x) for x in rules}
    prior=view.get("trialDrafts",[])+view.get("proof",[])
    for row in prior:
        report=row.get("examples") or {}
        if report.get("suite")!=suite or report.get("round")!=view.get("round"):continue
        for rule in report.get("verification",[]):
            target=mapping.get(rule["id"])
            if not target or target["kind"]!="property":continue
            for result in rule["results"]:
                if result["status"]!="VIOLATION":continue
                args=(result.get("witness") or {}).get("args")
                if type(args) is list and contracts.measured_input(target,args):
                    earlier=target.setdefault("regressions",[])
                    if args not in earlier and len(earlier)<8:earlier.append(args)
    return list(mapping.values())


def gap(rule, reason):
    return dict(id=rule["id"],file=rule["file"],label=rule["label"],domain=rule["domain"],
            results=[dict(method=name,status="INCONCLUSIVE",reason=reason) for name in rule["methods"]])


def pass_once(python,raw,temp):
    with tempfile.TemporaryDirectory(prefix="proof-",dir=temp) as d:
        env=dict(HOME=d,TMPDIR=d,PATH="/usr/bin:/bin",LANG="en_US.UTF-8",LC_ALL="en_US.UTF-8",
                 HYPOTHESIS_STORAGE_DIRECTORY=str(Path(d)/"properties"))
        p=subprocess.Popen([python,"-IBS",BASE/"proof_runner.py"],cwd="/",env=env,stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,start_new_session=True)
        try:
            output,_=p.communicate(raw,timeout=55)
        except BaseException:
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            p.wait()
            raise
    if p.returncode or len(output)>1_600_000:
        raise ValueError("Property runner did not complete.")
    return json.loads(output)


def validate(rule, result, text):
    need=proof_tools.need
    rows=result["results"]
    need(result["id"]==rule["id"] and result["source_sha256"]==sha(text.encode())
         and [r["method"] for r in rows]==rule["methods"],"The result refers to a different rule or source.")
    for evidence in rows:
        method,status=evidence["method"],evidence["status"]
        need(status in ("INCONCLUSIVE","TESTED","VIOLATION","VERIFIED") and evidence["reason"],
             "Unknown verification result.")
        need(status=="INCONCLUSIVE" or bool(evidence.get("control")),"No discriminating controls.")
        if status=="VERIFIED":
            need(method in ("Lean","Z3"),"A finite property is not a proof.")
            if method=="Lean":
                need(evidence.get("theorems") and evidence["checked_sha256"] and all(
                     t.get("statement") and t.get("statement_sha256") and set(t["axioms"])<=
                     {"propext","Classical.choice","Quot.sound"} for t in evidence["theorems"]),
                     "A statement or axiom report is unavailable.")
                if rule.get("required_statement"):
                    need([t["statement"] for t in evidence["theorems"]]==[rule["required_statement"]],
                         "The proof does not match the exact statement from the request.")
            if rule["kind"]=="property":
                need(rows[0]["status"]=="TESTED" and rows[0].get("model_agreed") is True and
                     evidence.get("model") and evidence.get("reference"),
                     "The implementation did not confirm the integer model.")
        if method=="Hypothesis" and status!="INCONCLUSIVE":
            inputs=evidence["inputs"]
            need(type(inputs) is list and 2<=len(inputs)<=162 and evidence["count"]==len(inputs)
                 and all(type(x) is list and contracts.measured_input(rule,x) for x in inputs)
                 and sha(encode(inputs).encode())==evidence["inputs_sha256"],
                 "The recorded inputs or their fingerprint are incomplete.")
            identifiers={encode(x) for x in inputs}
            need(len(identifiers)==len(inputs) and sum(contracts.applies(rule,x) for x in inputs)>=2
                 and all(encode(c["args"]) in identifiers for c in rule.get("rule_examples",[]))
                 and all(encode(x) in identifiers for x in rule.get("regressions",[]))
                 and (status!="VIOLATION" or encode(evidence["witness"]["args"]) in identifiers),
                 "The recorded input set omitted a required example or counterexample.")
        if method=="Hypothesis" and status!="INCONCLUSIVE" and "precision_examples" in rule:
            points=contracts.precision_inputs(rule)
            large=evidence.get("precision",[])
            need(len(points)==len(large) and len(evidence["inputs"])==evidence["count"]
                 and all(any(encode(x)==encode(arg) for x in evidence["inputs"]) for arg in points),
                 "A required exact integer observation is missing.")
            for args,item in zip(points,large,strict=True):
                exact=contracts.expected(rule,args)
                observed=item["observed"]
                need(encode(item["args"])==encode(args) and item["exact"]==str(exact)
                     and isinstance(observed,str) and 0<len(observed)<=900
                     and (status=="VIOLATION" or observed==encode({"value":exact})),
                     "The recorded boundary check conflicts with its rule or result.")
        if status=="TESTED":
            need(method=="Hypothesis" and evidence["count"]==len(evidence["inputs"])>=2 and
                 all(args in evidence["inputs"] for args in rule.get("regressions",[])),
                 "The property replay is incomplete.")
        if status=="VIOLATION" and method!="Lean":
            found=evidence["witness"]
            need((contracts.measured_input(rule,found["args"]) if method=="Hypothesis" else contracts.applies(rule,found["args"])) and
                 encode(contracts.expected(rule,found["args"]))==encode(found["expected"]) and
                 encode({"value":found["expected"]})!=encode(found["observed"]),"Invalid counterexample.")
            if method=="Hypothesis" and not contracts.applies(rule,found["args"]):
                need(any(encode(x["args"])==encode(found["args"]) and x["observed"]==encode(found["observed"])
                         for x in evidence["precision"]),"The boundary counterexample did not reproduce.")
        if workspace.SENSITIVE.search(encode(evidence).encode()):
            raise ValueError("Sensitive data cannot be reported.")
        evidence.update(version=VERSIONS[method])


def measure(flow,suite,files,python,canonical):
    rules=suite.get("obligations",[])
    if not rules:return []
    mark=flow.s["suite"]["sha256"]
    current=records(getattr(flow,"view",{}) or {},mark,rules)
    selected={n for row in current for n in (row["file"],row.get("toolchain")) if n and n in files}
    raw=canonical(dict(kit=str(flow.core.data/"kit"),files={k:files[k] for k in selected},obligations=current))
    try:
        responses=[]
        for _ in range(2):
            if getattr(flow,"view",None) and flow.view.get("job") and any(c["op"]=="stop" for c in
                    flow.db.pending(flow.view["id"],flow.view["job"])):
                raise Refused("Stopped before the next property or proof pass.")
            answer=pass_once(python,raw,flow.s["review"])
            if type(answer) is not list or len(answer)!=len(current):raise ValueError("Partial response.")
            responses.append((secrets.token_hex(16),answer))
        results=[]
        for rule,left,right in zip(current,responses[0][1],responses[1][1],strict=True):
            if canonical(left)!=canonical(right):
                results.append(gap(rule,"Independent measurements differed. Request fresh evidence."))
                continue
            try:
                stamp=sha(canonical(left))
                validate(rule,left,files.get(rule["file"],""))
                left.update(label=rule["label"],file=rule["file"],domain=rule["domain"],
                            replays=[dict(id=key,sha256=stamp) for key,_ in responses],
                            regressions=rule.get("regressions",[]))
                results.append(left)
            except (TypeError,KeyError,ValueError,AttributeError):
                results.append(gap(rule,"The receipt was incomplete, unexpected or unsafe to display."))
        return results
    except (OSError,ValueError,KeyError,subprocess.SubprocessError,RecursionError,TypeError):
        return [gap(row,"The independent proof runner did not finish within its resource budget.") for row in current]


def parts(report):
    for item in (report or {}).get("verification",[]):
        for result in item["results"]:
            yield item,result


def key(item,r):
    return item["id"]+"-"+r["method"].lower()


def problems(report):
    for item,r in parts(report):
        if r["status"] not in ("TESTED","VERIFIED"):
            yield dict(id=key(item,r),file=item["file"],check=item["label"],status=r["status"],
                 expected=item["domain"],actual=r.get("witness"),reason=r["method"]+" · "+r["reason"])


def preserved(before,after):
    by_name={key(item,r):r for item,r in parts(after)}
    for item,r in parts(before):
        new=by_name.get(key(item,r))
        if not new or r["status"]!="INCONCLUSIVE" and new["status"] not in ("TESTED","VERIFIED"):
            return False
        if r.get("scope") and r["scope"]!=new.get("scope"):
            return False
        if r["method"]=="Hypothesis" and "inputs" in r and not all(
                arg in new.get("inputs",[]) for arg in r["inputs"]):
            return False
    return not list(problems(after))


def summary(report):
    lines=[]
    for item,r in parts(report):
        extra=" · "+str(r["count"])+" inputs" if r.get("count") else ""
        lines.append(r["method"]+" "+r["status"]+extra)
    return " · ".join(lines[:6])+(" · more in Tests" if len(lines)>6 else "")


def compact(report):
    return [dict(rule=item["id"],file=item["file"],method=r["method"],outcome=r["status"],
                 domain=item["domain"],reason=r["reason"],
                 **{k:r[k] for k in ("count","witness","model","reference","theorems","precision") if k in r})
            for item,r in parts(report)]


def details(report):
    out=[]
    for item in report.get("verification",[]):
        out.append("**"+item["id"]+" · "+item["file"]+"**  \n"+item["label"]+"  \n"+item["domain"])
        for r in item["results"]:
            out.append("- "+r["method"]+" · "+r["status"]+" · "+r["reason"])
            if r.get("witness"):out.append("  Counterexample `"+encode(r["witness"])[:320].replace("`","ˋ")+"`")
            for sample in r.get("precision",[]):
                out.append("  Exact integer · `"+encode(sample["args"])+"` → "+sample["exact"]+
                           " · observed `"+sample["observed"][:150].replace("`","ˋ")+"`")
            if r.get("model"):
                out.append("  Model `"+r["model"]+"` · Rule `"+r["reference"]+"`")
            for theorem in r.get("theorems",[])[:8]:
                out.append("  `"+theorem["statement"].replace("`","ˋ")+"`  \n  Axioms · "+(", ".join(theorem["axioms"]) or "none"))
        if item.get("regressions"):
            out.append("  Earlier counterexamples included · `"+encode(item["regressions"])[:320].replace("`","ˋ")+"`")
        if item.get("replays"):
            out.append("  "+str(len(item["replays"]))+" matching independent measurements.")
    if out:out.append(BOUNDARY)
    return out


def show(view):
    if not view or not view.get("testSuite"):
        return ("**Iceblock · properties and proofs**\n\nNo project rule is frozen in this chat yet. "
                "Try `Frostbolt: autopilot python Write clamp_score(score). Clamp integer scores to the range 0–100 and preserve values inside it.` "
                "Use `Frostbolt: tools` to check the local tools.")
    suite=view["testSuite"]
    lines=["**Iceblock · properties and proofs**"]
    if view.get("sourceOnly"):
        lines.append("Source only was selected. No executable checks or proofs ran.")
    if not view.get("sourceOnly") and suite.get("profile",{}).get("verification"):
        lines.append("**Applicable tools to consider**  \n"+"  \n".join(suite["profile"]["verification"]))
    if not suite.get("obligations"):
        lines.append("There is no supported property or theorem for this plan. See `Frostbolt: tests` for finite examples and gaps.")
        lines.extend(suite.get("limits",[])[:5])
    else:
        for r in suite["obligations"][:30]:
            lines.extend([r["id"]+" · "+r["file"]+" · "+r["label"]+"  \n"+r["domain"],
                          "Requirement · “"+r["basis"]+"”"])
            if r.get("precision_examples"):
                lines.append("Exact-integer boundary · "+str(len(r["precision_examples"]))+
                             " cases with safe inputs and results beyond JavaScript Number precision.")
        rows=sorted([p for p in view.get("trialDrafts",[])+view.get("proof",[])
                     if p["round"]==view["round"] and p.get("examples",{}).get("verification")],
                    key=lambda p:p["examples"]["measured"])
        if rows:
            for row in rows:
                lines.append(row["stage"].capitalize()+" · "+row["role"]+" · "+summary(row["examples"]))
                if row is not rows[-1]:
                    for item,step in parts(row["examples"]):
                        if step.get("witness"):
                            lines.append("  "+step["method"]+" · "+item["file"]+" · `"+encode(step["witness"])[:320].replace("`","ˋ")+"`")
            latest=rows[-1]
            lines.extend(details(latest["examples"]))
            lines.append("Latest receipt · `"+latest["examplesRecord"]+"`")
        else:lines.append("Measurement pending. "+BOUNDARY)
    return "\n\n".join(lines)


def health(root,cache):
    """Run a good expression, an error missed by its fixed examples and a named theorem."""
    from types import SimpleNamespace
    from . import trials
    items=[]
    contents={}
    for i,(name,expression) in enumerate([("good.py","min(100,max(x,0))"),("fault.py","42 if x==73 else min(100,max(x,0))")]):
        contents[name]="def score(x):return "+expression
        anchors=[dict(id=str(i),file=name,kind="py",call="score",args=[x],expect=y) for i,(x,y) in enumerate([(-1,0),(105,100)])]
        req=dict(file=name,call="score",basis="Clamp integers",rule="max(0,min(x,100))",parameters=["x"])
        items.append(dict(id="check-"+str(i),**contracts.validate(req,"Clamp integers",anchors)))
    contents["fault_string.py"]="def reverse_text(text): return text"
    textcheck=dict(file="fault_string.py",call="reverse_text",basis="Reverse text",operation="reverse")
    controls=[dict(file="fault_string.py",id=str(i),kind="py",call="reverse_text",args=[x],expect=x[::-1])
              for i,x in enumerate(["abc","ab"])]
    items.append(dict(id="check-string",**contracts.validate(textcheck,"Reverse text",controls)))
    contents["Count.lean"]="import Std\ntheorem zeroRight (x : Nat) : x + 0 = x := by rfl"
    items.append(dict(file="Count.lean",kind="lean",methods=["Lean"],label="Count",domain="Nat",id="check-2"))
    sample=SimpleNamespace(core=SimpleNamespace(data=root),view={},s=dict(review=str(cache),suite=dict(sha256=trials.digest(items))))
    result=measure(sample,dict(obligations=items),contents,trials.adapter_python(),trials.canonical)
    good,bad,string_bad,named=[{m["method"]:m for m in item["results"]} for item in result]
    caught=bad["Z3"].get("witness",{}).get("args")==[73] and bad["Z3"]["status"]=="VIOLATION"
    return {
        "Hypothesis":(good["Hypothesis"]["status"]=="TESTED" and good["Hypothesis"].get("count",0)>=30
                        and string_bad["Hypothesis"]["status"]=="VIOLATION" and string_bad["Hypothesis"].get("witness") is not None),
        "Z3":good["Z3"]["status"]=="VERIFIED" and caught,
        "Lean":(good["Lean"]["status"]=="VERIFIED" and named["Lean"]["status"]=="VERIFIED"
                and named["Lean"]["theorems"][0]["axioms"]==[] and bad["Lean"]["status"]!="VERIFIED"),
    }


def benchmark(core, previous=None):
    from .kit import COMMANDS
    if previous:
        run,seal=previous
        require(re.fullmatch(r"[0-9]{8}T[0-9]{6}\.[0-9]{6}Z-[0-9a-f]{10}",run) and re.fullmatch(r"[a-f0-9]{64}",seal),
                "Use the Iceblock benchmark run ID and seal shown in this chat.")
    else:
        check=core.process(COMMANDS[1],["bench","--json"],timeout=600)
        result=json.loads(check.stdout)
        require(check.returncode in (0,1,2) and result.get("run") and result.get("seal_sha256")
                and result.get("current_engine") is True, "The original benchmark did not return a current record.")
        run,seal=result["run"],result["seal_sha256"]
    audit=core.process(COMMANDS[1],["metrics","--run",run,"--seal",seal,"--json"],timeout=240)
    data=json.loads(audit.stdout)
    require(audit.returncode==0 and data.get("current_engine") is True and data.get("run")==run
            and data.get("seal_sha256")==seal,"Iceblock could not validate that benchmark and its seal.")
    return "\n\n".join(["**Iceblock 0.6 · checker benchmark**",
        str(data["correct_decisions"])+" correct decisions in "+str(data["attempts"])+" runs across "+str(data["pairs"])+" pairs.",
        "False passes · "+str(data["false_passes"])+"  \nFalse alarms · "+str(data["false_alarms"])+
        "  \nUnsupported proof claims · "+str(data["proof_overclaims"])+"  \nPaired result changes · "+str(data["pair_changes"]),
        "These synthetic cases measure the checker. They do not rate a live model or any of your projects.",
        "Reopen this result with `Frostbolt: metrics "+run+" "+seal+"`"])


# The 0.6 doctor discovers the component driver by path. Calibrate it as
# well. A browser that is visible but cannot start is a coverage gap.
_COMPONENT_TEST="""
import json,sys
from pathlib import Path
from types import SimpleNamespace
kit,folder=map(Path,sys.argv[1:])
sys.path.insert(0,str(kit))
from engine import drivers
snap=SimpleNamespace(kit=kit,root=folder,folder=folder,
    driver={"entry":"control.cjs","kind":"browser","timeout":30})
versions=drivers.versions(snap)
values,details=drivers.invoke(snap,"sample",{"run":"control","probes":[
    {"id":"idle","input":False},{"id":"click","input":True}]})
if (values!={"run":"control","observations":[{"id":"idle","value":"Start"},{"id":"click","value":"Done"}]}
   or not details["browser"]["closed"] or len({row["sha256"] for row in details["screenshots"]})!=2):
    raise ValueError("Incomplete browser control")
print(json.dumps([versions["node"],details["browser"]["playwright"],details["browser"]["browser"]]))
"""
_COMPONENT_JS="""module.exports={
 load:()=>'<button>Start</button><script>document.querySelector("button").onclick=e=>e.target.textContent="Done"</script>',
 ready:async page=>page.locator("button").isVisible(),
 observe:async(page,click)=>{
    const button=page.locator("button"); if(click)await button.click(); return button.textContent();
 }}"""


def component_health(core):
    from .kit import COMMANDS
    with proof_tools.command_environment(core.env,COMMANDS[2],["doctor"]) as env:
        home=Path(env["HOME"])
        need=proof_tools.need
        need(home!=Path(core.env["HOME"]) and home.parent==Path(core.env["TMPDIR"]),"Missing component environment.")
        (home/"control.cjs").write_text(_COMPONENT_JS)
        run=subprocess.run([sys.executable,"-IBc",_COMPONENT_TEST,core.kit/"iceblock",home],
                cwd=home,env=env,timeout=50,capture_output=True)
        need(run.returncode==0 and len(run.stdout)<800,"The original browser driver could not complete its controls.")
        versions=json.loads(run.stdout)
        need(len(versions)==3 and all(re.fullmatch(r"v?[0-9.]+",x) for x in versions),
             "Unexpected driver version.")
        return "Node "+versions[0]+" · Playwright "+versions[1]+" · Chromium "+versions[2]


def diagnostics(root,bench=False,previous=None):
    """Fixed synthetic controls only. No project code, delegation or implicit test registration."""
    from .kit import Coordinator,COMMANDS
    core=Coordinator(root,root,{},lambda:None)
    if bench or previous:
        return benchmark(core,previous)
    doctor=core.process(COMMANDS[2],["doctor"],timeout=100)
    lines=["**Frostbolt "+VERSION+" · verification tools**",
           "Checked inside the private Hermes kit. No project code or approved test was run.",
           "```text\n"+"\n".join(doctor.stdout.splitlines()[1:])+"\n```"]
    try:
        controls=core.process(COMMANDS[2],["adapter","--json"],timeout=70)
        data=json.loads(controls.stdout)
        count=data.get("run")
        verified=(controls.returncode==0 and data["outcome"]=="TESTED" and count==len(data["cases"])>0 and not data["failures"])
        packing=core.process(COMMANDS[2],["python",core.kit/"iceblock/examples/packing.py"],timeout=70)
        lines.append("**Original Z3 adapter** · "+(str(count)+" controls passed" if verified else "inconclusive")+
                     ("  \nPacking example · 0–40 parcels and rates 2–9 verified." if verified and packing.returncode==0
                     and packing.stdout.startswith("VERIFIED  packing invoice arithmetic") else "  \nPacking example · inconclusive"))
    except (ValueError,KeyError,TypeError,Refused):
        lines.append("**Original Z3 adapter** · unavailable or inconclusive")
    with tempfile.TemporaryDirectory(dir=root/"tmp",prefix="samples-") as tmp:
        measured=health(root,tmp)
    lines.append("**Independent sample checks**  \n" +
             "  \n".join(name+" · "+("passed" if ok else "unavailable or inconclusive") for name,ok in measured.items()))
    try:
        component=component_health(core)
        lines.append("**Original browser driver** · "+component+"  \nAn offline click changed the result. Both screenshots were captured and the browser closed.")
    except (TypeError,ValueError,KeyError,OSError,subprocess.SubprocessError):
        lines.append("**Original browser driver** · unavailable or inconclusive. The launch or control did not finish.")
    found=[]
    for name in ("swift","swift-test","xcodebuild","xcresulttool","lldb","xctrace"):
        try:
            proof_tools.native_paths([name])
            found.append(name)
        except (OSError,ValueError,subprocess.SubprocessError):
            pass
    lines.append("**Apple tools found** · "+(", ".join(found) or "none")+
                 "  \nDiscovery only. A reviewed target is required for builds, tests, debugging and profiling.")
    from . import qa_lab,routes
    ready=[]
    missing=[]
    for kind in ("pytest","node","shell","go","cargo","lake","swift","xcode"):
        try:
            qa_lab.runtime(core,kind)
            ready.append(routes.NAMES[kind])
        except (Refused,OSError,ValueError,KeyError,RuntimeError,subprocess.SubprocessError):
            missing.append(routes.NAMES[kind])
    lines.append("**Project test drivers available**  \n"+(", ".join(ready) or "None")+
                 ("  \nTools to review · "+", ".join(missing) if missing else "")+
                 "  \nAvailability checks only. Each project needs its own evidence.")
    lines.append("**Recurring project tests**  \nFor an optional recurring test, select tools with `Tools: lean, lake, z3`. "
                 "Other supported names include elan, node, playwright, chromium and the Apple tools listed above.")
    lines.extend(["Iceblock chooses supported examples, properties and theorem checks from the goal and selected sources. "
                  "Supported project tests and builds are prepared automatically. Approve them in this chat with the code offered for that run.",
                  "Use `Frostbolt: setup` to see permissions, extra test results and gaps.",
                  "`Frostbolt: tests` shows the project checks. `Frostbolt: proofs` shows the mathematical scope. "
                  "`Frostbolt: bench` runs the original synthetic checker benchmark."])
    return "\n\n".join(lines)
