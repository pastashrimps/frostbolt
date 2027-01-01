"""Independent source observers, typed links and review guard checks. No project modules are imported."""
import copy, json, os, sys, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from procedures import Reader
from exercise import Flow,Store,Refused
from frostbolt import procedures, requirements, source_rules, trials, contracts

GOAL=("Build a small offline utility for reviewing budgets. In plan.py write one pure synchronous function "
      "supply(orders, boxes). Both inputs are integers. Return twice the box count minus orders. "
      "No imports or I/O. Use a delightful interface.")
SOURCE="def supply(orders, boxes):\n    return 2 * boxes - orders\n"
BASE=dict(file="plan.py",call="supply",basis="twice the box count minus orders")
EXAMPLES=[dict(BASE,args=[3,1],expect=-1),dict(BASE,args=[0,7],expect=14)]
RULE=dict(BASE,parameters=["orders","boxes"],rule="2*boxes-orders")
def inspect(op,body):
    spec={"op":op}
    if op=="interface":
        spec.update(name="supply",parameters=["orders","boxes"],single=True)
    return source_rules.observe({"inspect":spec},body)

def unit():
    yes={"value":True}
    no={"value":False}
    for op in source_rules.LABELS:
        assert inspect(op,SOURCE)==yes
        assert inspect(op,'"""print(imported), open, from os import path."""\n'+SOURCE)==yes
        for body in ("","def broken(","return 4",None,"#"*131073):
            assert "gap" in inspect(op,body)
    for other in [
        SOURCE.replace("orders, boxes","boxes, orders"),
        SOURCE.replace("orders, boxes","orders, boxes=1"),
        SOURCE.replace("orders, boxes","*, orders, boxes"),
        "async "+SOURCE,SOURCE+SOURCE,SOURCE.replace("return","yield"),
        SOURCE+"\ndef helper(n): return n\n",
        SOURCE.replace("supply","another")]:
        assert inspect("interface",other)==no,other
    assert "gap" in inspect("interface","@unchecked\n"+SOURCE)
    for op in ("pure","io"):
        for call in ("print(orders)","open('note')","input()"):
            assert inspect(op,SOURCE.replace("return",call+"\n    return"))==no
        for code in ("eval('1')","callback()","a.b()","globals()", "vars()", "f = input"):
            assert "gap" in inspect(op,SOURCE.replace("return",code+"\n    return"))
    assert "gap" in inspect("pure","def f(a):\n    a.append(1)\n    return 0")
    assert "gap" in inspect("pure","def f(a):\n    a += [1]\n    return 0")
    for command in ("import math","from math import cos","__import__('math')"):
        assert inspect("imports",SOURCE.replace("return",command+"\n    return"))==no
    assert "gap" in inspect("imports","def x(): return eval('1')")
    print("PASS · full AST, explicit mismatches, nested imports, I/O, decorators, shadowed effects and unknowns")
    def plan(text, *,files=None,examples=EXAMPLES,with_rule=True,permit=True):
        chosen=[dict(c,id="case-"+str(i+1),kind="py" if c["file"].endswith(".py") else "js") for i,c in enumerate(examples)]
        rules=[dict(contracts.validate(RULE,text,chosen), id="rule-1")] if with_rule else []
        links,notes,gaps=requirements.freeze(text,files or ["plan.py"],chosen,rules,permit_growth=permit)
        return chosen,procedures.citations(text,chosen,rules,links),gaps
    rows,trace,gaps=plan(GOAL)
    assert [len(c["cases"]) for c in trace]==[2,2,6,3,2,0],trace
    assert len(rows)==9 and len(gaps)==1 and "appearance" in gaps[0] and not trace[-1].get("methods")
    assert [c["args"] for c in rows if c.get("derived") and c.get("call")]==[[-1,-1],[0,0],[1,1]]
    assert all(x["expect"]==x["args"][1]*2-x["args"][0] for x in rows if x["kind"]=="py")
    assert not any(c.get("inspect") for c in plan("No imports or I/O.",files=["plan.py","types.py"],with_rule=False)[0])
    for phrase in ("No imports if possible.", "Do not require offline mode.", "No imports except math.",
                   "Offline is not required.", "A pure function is optional.","Avoid offline use."):
        checks,refs,_=plan(phrase,with_rule=False)
        assert not refs[0]["cases"] and len(checks)==2,(phrase,refs)
    constrained,refs,shortfalls=plan("No imports or extra files.",with_rule=False)
    assert refs[0]["cases"] and constrained[-1]["inspect"]["op"]=="imports"
    assert any("additional files" in x for x in shortfalls)
    assert not any(c.get("derived") for c in plan("Both inputs are integers.",with_rule=False)[0])
    assert "finite" in plan("Both inputs are integers.",with_rule=False)[1][0]["methods"][0]["method"]
    assert not any(c.get("derived") for c in plan(GOAL.replace("are integers","are integers from 0 through 9"))[0] if c.get("call"))
    assert not plan("Both inputs are integers.",with_rule=False,examples=[dict(EXAMPLES[0],args=[False,1]),EXAMPLES[1]])[1][0]["cases"]
    # No new call is allowed to reintroduce an input with discarded, contradictory expectations.
    assert len([c for c in plan(GOAL,permit=False)[0] if c.get("call")])==2
    pair="plan.py and plan.js implement the same function supply(orders, boxes)."
    more=[dict(x,file="plan.js",args=[1,1],expect=1) for x in EXAMPLES[:1]]+[dict(EXAMPLES[0],file="plan.js")]
    linked,refs,_=plan(pair,files=["plan.py","plan.js"],examples=EXAMPLES+more,with_rule=False)
    assert len(linked)==6 and len(refs[0]["cases"])==6
    assert len(plan(pair.replace("the same","different"),files=["plan.py","plan.js"],examples=EXAMPLES+more,with_rule=False)[0])==4
    more[-1]["expect"]=12
    assert plan(pair,files=["plan.py","plan.js"],examples=EXAMPLES+more,with_rule=False)[2]
    try:procedures.citations("Check it.",[],[],[dict(clause=0,method="pretend",ids=["case-34"])])
    except Refused:pass
    else:raise AssertionError("unknown evidence was mapped")
    page,script="page.html","compute.js"
    browser=dict(kind="web",file=page,steps=[["fill","#units","1"]],check=["text","#total"],expect="2",id="case-1")
    functions=[dict(c,kind="js",file=script,call="double",args=[i],expect=2*i,id=f"case-{i+1}") for i,c in enumerate(EXAMPLES,1)]
    def inspect_browser(text,files=(page,script),journey=browser):
        rows=copy.deepcopy([journey,*functions])
        refs,notes,limits=requirements.freeze(text,files,rows,[])
        return [x["check"] for x in rows[3:]],refs,limits
    classic="Use a classic script for compute.js, with a standalone function."
    labels="Use labelled integer fields #units."
    explicit,refs,limits=inspect_browser(classic+" "+labels)
    assert explicit==[["classic",script],["labeled","#units"]]
    assert len(refs)==3 and not limits
    assert refs[1]["ids"]==["case-2","case-3"]
    for text in ("Don't use a classic script for compute.js.","A classic script for compute.js is optional.",
            "Use a classic script for unknown.js.","Use a classic script for compute.js or a module.",
            "Use a classic script for compute.js if possible.","Never use labeled fields #units.",
            "Don't load compute.js on page.html.", "Avoid loading compute.js on page.html.",
            "Use labeled inputs #units and #other.","Use labeled inputs #units or #other."):
        assert not inspect_browser(text)[0],text
    assert not inspect_browser(classic,(page,script,"two.html"))[0]
    action=lambda x:[["fill","#units",x],["click","@Add"]]
    three=action("3")+action("9")+action("1")
    original=dict(browser,check=["count","#rows li"],expect=3,steps=three)
    order="Prepend each result to #rows. Persist the list on reload."
    assert inspect_browser(order,journey=original)[0]==[["restoredOrder","#rows li"]]
    for x in [dict(original,steps=action("1")*3),dict(original,steps=three[:4]),dict(original,expect=2),
              dict(original,check=["count","#other li"]),dict(original,steps=three[:4]+[["reload"]]+three[4:])]:
        assert not inspect_browser(order,journey=x)[0]
    for phrase in ["Do not restore the list on reload.","Keep the list empty on reload.","Restore the list sorted on reload.",
                   "Persist the #other list on reload."]:
        assert not inspect_browser("Prepend each result to #rows. "+phrase,journey=original)[0]
    for check in [["classic",script],["labeled","#units"],["restoredOrder","#rows li"]]:
        try:trials.validate(dict(file=page,basis="script",steps=[],check=check,expect=True),classic,{page,script},[page,script])
        except Refused:pass
        else:raise AssertionError("A designer supplied a host-only browser probe.")
    explicit="Clicking #clear empties the list and it stays empty on reload."
    saved=action("1")+[["click","#clear"],["reload"]]
    restore=dict(original,expect=0,steps=saved,basis=explicit)
    paired,notes=trials.complete_journeys(explicit,"",[restore])
    assert len(paired)==2 and paired[-1]["steps"]==saved[:-1] and not paired[-1]["expect"]
    assert len(trials.complete_journeys(explicit,"",paired)[0])==2
    assert trials.complete_journeys(explicit,"",[paired[-1]])[0][1]["steps"]==saved
    for unsafe in [explicit.replace("#clear","#close"),"Never "+explicit,"Optionally "+explicit,explicit.replace("empties","only after confirmation empties")]:
        assert len(trials.complete_journeys(unsafe,"",[restore])[0])==1
    capped="Prepend the newest two results to #rows. Persist the list on reload."
    active=dict(original,steps=three,check=["text","#rows"],expect="1 9",basis="Prepend")
    replay,notes=trials.complete_journeys(capped,"",[active])
    assert len(replay)==2 and replay[1]["steps"]==three+[["reload"]] and replay[1]["expect"]=="1 9"
    for unsafe in [capped.replace("two","three"),capped.replace("#rows","#more"),capped.replace("the list","the #other list")]:
        assert len(trials.complete_journeys(unsafe,"",[active])[0])==1
    # A citation is valid only for the requested function and the page state
    # that actually exposes the field. Do not bind unrelated controls.
    named=classic.replace("function.","function triple(x).")
    observed,refs,limits=inspect_browser(named)
    assert observed==[["classic",script]] and len(refs)==1 and limits
    assert len(inspect_browser(named.replace("triple","double"))[1])==2
    assert not inspect_browser("Use a classic script for compute.js or inline JavaScript.")[0]
    assert inspect_browser("Use a classic script for helper.cjs.",(page,"helper.cjs"))[0]==[["classic","helper.cjs"]]
    later=dict(browser,steps=[["click","#open"],*browser["steps"]])
    opening=[later]
    requirements.freeze(labels,[page],opening,[])
    assert opening[-1]["steps"]==[["click","#open"]] and opening[-1]["check"]==["labeled","#units"]
    after_four=three+action("7")
    for end in ([],[["reload"]]):
        items=[dict(original,steps=after_four+end)]
        requirements.freeze(order.replace("on reload","after reload"),[page],items,[])
        assert items[-1]["steps"]==after_four+[["reload"]] and items[-1]["check"][0]=="restoredOrder"
    assert not inspect_browser(order,journey=dict(original,steps=three+[["click","@Save"],["reload"]]))[0]
    for expression in ("Persist only the list count on reload.","Persist the list on reload if enabled.",
                       "Persist the list length on reload.","Restore the list sorted on reload."):
        assert not inspect_browser("Prepend each result to #rows. "+expression,journey=original)[0]
        assert trials.complete_journeys("Keep the newest two in #rows. "+expression,"",[active])[0]==[active]
    ambiguous="Keep the newest two results in #rows and total in #sum. Persist the list on reload."
    distractor=dict(active,check=["text","#sum"])
    assert trials.complete_journeys(ambiguous,"",[distractor,active])[0]==[distractor,active]
    assert trials.complete_journeys("On index.html keep the newest two in #rows. On index.html persist the list on reload.",
        "",[active],files=[page,"index.html"])[0]==[active]
    for clause,r in [
            ("Clicking #clear empties the list immediately, but reload restores previous rows.",paired[0]),
            ("On other.html "+explicit,restore),(explicit.replace("the list","#other"),restore),
            (explicit,dict(restore,steps=[["fill","#units","1"],["press","#units","Tab"],*saved[-2:]])),
            (explicit,dict(restore,check=["count","#status"]))]:
        assert trials.complete_journeys(clause,"",[r])[0]==[r]
    # Exercise the real freeze boundary before it writes a suite. A third,
    # consistent example must never resurrect either discarded expectation.
    from types import SimpleNamespace
    from unittest.mock import patch
    for clause,r in [(explicit,restore),(capped,active)]:
        data={k:r[k] for k in ["file","steps","check","expect","basis"]}
        first=dict(data,steps=r["steps"][:-1] if r is restore else r["steps"]+[["reload"]])
        raw=[first,data,dict(data,expect=1 if r is restore else "9 1")]
        flow=SimpleNamespace(view=dict(goal=clause,files=[page],sourceOnly=False,round=1,id="0"*24),s=dict(review="unused"))
        with patch.object(trials,"directory",lambda path:path),patch.object(trials.project,"save",side_effect=StopIteration) as capture:
            try:trials.freeze(flow,[page],{"tests":raw},"Test designer")
            except StopIteration:pass
            suite=capture.call_args.args[1]
            assert any("Conflicting expectations" in x for x in suite["limits"])
            assert len(suite["cases"])==1 and suite["cases"][0]["steps"]==first["steps"]
    print("PASS · conflicting predictions stay discarded, full submission sequences, scope, visibility and partial storage")
    print("PASS · pair the exact clear journey and a capped list across reload, preserve original expectations")
    print("PASS · scoped references, signed probes, no speculative labels, paired files and conflicting answers")

def execute(home):
    h=home/".hermes"
    h.mkdir()
    db=Store(h)
    f=Reader()
    def send(session, cmd):
        message=Flow(h,session,f).command(cmd)
        v,s=db.load(session)
        assert v and v["phase"]=="decision" and not v.get("attention"),(message[:900],v and v["phase"],v and v.get("attention"))
        return v,s
    def close(session,v):
        Flow(h,session,f).command("stop "+v["code"])
    f.answers.update(catchup=dict(fact="Start with blank private files."),
        research=dict(plan="Provide a pure supply function.",markers=["supply"]),
        design=dict(review="Check signature and an interior input.",counterexample="Reordered arguments can still return an expected answer.",blocking=False),
        tests=dict(tests=EXAMPLES,properties=[RULE],limits=[]),
        build=dict(files={"plan.py":SOURCE.replace("orders, boxes","boxes, orders").replace("2 * boxes - orders","2 * orders - boxes")}),
        correct=dict(files={"plan.py":SOURCE}),
        review=dict(specification=dict(summary="Checked the corrected output.",violations=[],suggestions=[]),
                  standards=dict(summary="Checked the changed files.",violations=[],suggestions=[]),limits=[]))
    v,s=send("shape","autopilot project "+GOAL+"\nFiles: plan.py")
    suite=v["testSuite"]
    assert v["correction"]["outcome"]=="Passed" and len(v["trialDrafts"])==2
    first,second=[r["examples"] for r in v["trialDrafts"]]
    assert first["failed"]==["case-3"] and first["passed"]==8 and first["outcome"]=="VIOLATION",first
    assert second["passed"]==second["total"]==9 and second["suite"]==first["suite"]==suite["sha256"]
    assert v["result"]["outcome"]=="TESTED" and v["reports"][-1]["incomplete"]
    plan=v["procedure"]
    assert len(plan["trace"])==6 and not plan["trace"][-1]["cases"]
    summary=Flow(h,"shape",f).command("procedure")
    assert "Linked checks passed" in summary and "Use a delightful interface. → No direct citation" in summary,summary
    last=v["reports"][-1]
    status=procedures.referenced_outcomes(plan,last)
    assert status["case-3"]=="TESTED" and "VERIFIED" in status["rule-1"]
    assert not procedures.referenced_outcomes(plan,dict(last,job="stale"))
    assert not procedures.referenced_outcomes(plan,dict(last,round=0))
    record=copy.deepcopy(v)
    record["procedure"]["trace"][0]["methods"][0]["ids"].append("case-99")
    try:procedures.verify(record,s)
    except Refused:pass
    else:raise AssertionError("a fake coverage link was accepted")
    record=copy.deepcopy(v)
    record["testSuite"]["cases"][2]["inspect"]["parameters"].reverse()
    try:trials.verify(record,s)
    except Refused:pass
    else:raise AssertionError("a changed signature was accepted")
    close("shape",v)
    print("PASS · the wrong signature alone triggered automatic repair, attested trace, remaining subjective gap, stale and forged evidence refused",flush=True)
    goal=("Make an offline counter. The page index.html must load theme.css and counter.js. "
          "Use a classic script for counter.js. Use a labeled integer field #start. "
          "Clicking #more increases #number from zero to one. "
          "Prepend the submitted value to #log. Persist the list on reload. "
          "Clicking #clear empties the list and it stays empty on reload.")
    page='<!DOCTYPE html><html><head><title>Track</title><link rel="stylesheet" href="theme.css"></head><body><label for="start">From</label><input id="start" type="number" placeholder="Start"><button id="more">More</button><span id="number">0</span><ul id="log"></ul><button id="clear">Clear</button><script src="counter.js"></script></body></html>'
    files={"index.html":page,"theme.css":"body{background:ivory;}","counter.js":"document.querySelector('#more').onclick=()=>document.querySelector('#number').textContent='1';"}
    files["counter.js"]+="""
const input=document.querySelector("#start");
const saved=JSON.parse(localStorage.items||"[]");
function paint(){
 const log=document.querySelector("#log");log.replaceChildren();
 for(const value of saved){const row=document.createElement('li');row.textContent=value;log.append(row)}
}
document.querySelector("#more").addEventListener("click",()=>{
 saved.unshift(input.value);localStorage.items=JSON.stringify(saved);paint()
});
document.querySelector("#clear").onclick=()=>{localStorage.removeItem("items");saved.length=0;paint()};
paint();"""
    t=[dict(file="index.html",basis="increases #number",steps=steps,check=["text","#number"],expect=str(len(steps))) for steps in [[],[["click","#more"]]]]
    t.append(dict(file="index.html",basis="labeled integer field",steps=[["fill","#start","7"]],check=["value","#start"],expect="7"))
    add=lambda x:[["fill","#start",x],["click","#more"]]
    journey=add("1")+add("9")+add("3")
    after=add("5")+[["click","#clear"],["reload"]]
    t.append(dict(file="index.html",basis="stays empty on reload",steps=after,check=["count","#log li"],expect=0))
    for tail in ([],[["reload"]]):
        t.append(dict(file="index.html",basis="Persist the list on reload",steps=journey+tail,check=["count","#log li"],expect=3))
    f.answers.update(research=dict(plan="Provide the requested files. Use button #more and span #number.",markers=["more"]),
                   tests=dict(tests=t,limits=[]),build=dict(files=files))
    v,s=send("assets","autopilot project "+goal+"\nFiles: index.html, theme.css, counter.js\nRepairs: manual")
    plan=v["procedure"]
    assert plan["mode"]=="generated" and plan["sources"]==3
    rows=v["testSuite"]["cases"]
    assert len([r for r in rows if r["check"][0]=="loaded"])==2
    assert len(plan["trace"][1]["methods"])==2
    result=v["reports"][-1]
    receipt=result["features"][0]
    assert result["examples"]["passed"]==len(rows) and result["examples"]["outcome"]=="TESTED"
    assert receipt["outcome"]==receipt["controls"]=="TESTED" and receipt["native"]["passed"]==len(rows)
    assert receipt["coverage"]["replays"]==2 and receipt["native"]["skipped"]==0
    from types import SimpleNamespace
    partial=dict(files)
    partial["index.html"]=page.replace('<link rel="stylesheet" href="theme.css">','')
    stub=SimpleNamespace(s=s,core=SimpleNamespace(data=h/"plugin-data/frostbolt"))
    resp=trials.execute(stub,v["testSuite"],partial,trials.digest(partial))
    missing=next(r for r in rows if r["check"]==["loaded","theme.css"])
    assert [r["id"] for r in resp["checks"] if r["status"]!="TESTED"]==[missing["id"]],resp
    assert next(r for r in resp["checks"] if r["id"]==missing["id"])["status"]=="VIOLATION"
    # In each variant, clicks, counts, script downloads and CSS still work.
    # The module changes its tag to look classic after parsing.
    for how,body in [
            ("restoredOrder",page),
            ("classic",page.replace('<script src=', '<script type="module" src=')),
            ("labeled",page.replace('for="start"','for="other"'))]:
        variant={**files,"index.html":body}
        if how=="restoredOrder":
            variant["counter.js"]=variant["counter.js"].replace('||"[]");','||"[]").reverse();')
        if how=="classic":variant["counter.js"]+="document.querySelector('script').removeAttribute('type');"
        measured=trials.execute(stub,v["testSuite"],variant,trials.digest(variant))
        wanted=next(r["id"] for r in rows if r["check"][0]==how)
        assert [(r["id"],r["status"]) for r in measured["checks"] if r["status"]!="TESTED"]==[(wanted,"VIOLATION")],measured
    order=next(r for r in rows if r["check"][0]=="restoredOrder")
    assert order["steps"]==journey+[["reload"]]
    assert sum(r["check"][0]=="restoredOrder" for r in rows)==1
    same={**files,"counter.js":files["counter.js"].replace("saved.unshift(input.value)",'saved.unshift("9")')}
    unresolved=trials.execute(stub,dict(cases=[order]),same,trials.digest(same))
    assert unresolved["checks"][0]["status"]=="INCONCLUSIVE",unresolved
    original=next(r for r in rows if r.get("steps")==after)
    immediate=next(r for r in rows if r.get("steps")==after[:-1])
    stale={**files,"counter.js":files["counter.js"].replace("saved.length=0;paint()","saved.length=0")}
    measured=trials.execute(stub,dict(cases=[original,immediate]),stale,trials.digest(stale))
    assert [s["status"] for s in measured["checks"]]==["TESTED","VIOLATION"],measured
    present=next(r for r in rows if r["check"]==["populated","#log li"])
    assert present["steps"]==after[:-2]
    ghost={**files,"counter.js":files["counter.js"].replace("saved.unshift(input.value);","")}
    empty=trials.execute(stub,dict(cases=[present,original,immediate]),ghost,trials.digest(ghost))
    assert [s["status"] for s in empty["checks"]]==["VIOLATION","TESTED","TESTED"],empty
    form={"index.html":'<!doctype html><title>Start</title><button id="open" onclick="document.querySelector(\'input\').hidden=false">Open</button><label>Number<input id="start" hidden></label>'}
    probe=next(r for r in rows if r["check"][0]=="labeled")
    delayed=dict(probe,id="later",steps=[["click","#open"]])
    shown=trials.execute(stub,dict(cases=[probe,delayed]),form,trials.digest(form))
    assert [s["status"] for s in shown["checks"]]==["VIOLATION","TESTED"],shown
    print("PASS · before Clear, a populated list is required. Delayed labeled fields checked at their actual use.")
    print("PASS · after-only example passed a stale list and the new immediate case rejected it")
    print("PASS · classic script, label and reordered list detected. Identical restored rows cannot establish order.")
    close("assets",v)
    print("PASS · real offline asset loads, positive and negative controls, page still worked but an omitted stylesheet was detected",flush=True)

def quote_checks():
    """Adjacent quotations are context, never blanket evidence for a whole brief."""
    goal=("Measure usable tank space. From capacity litres subtract load and an 11 litre reserve. "
          "Return at least zero. Write a manual.")
    a,b,c,d=requirements.clauses(goal)
    def claim(basis,rule="max(0,capacity-load-11)",params=None):
        names=params or ["capacity","load"]
        return dict(kind="property",file="tank.py",call="space",basis=basis,language="py",
            expression=contracts.parse_rule(rule,names),id="rule-1",parameters=names,ranges=[None]*len(names))
    prop=claim(goal)
    examples=[dict(kind="py",file="tank.py",call="space",id="case-"+str(i),args=p,basis=c,expect=v)
              for i,(p,v) in enumerate([([10,12],0),([30,2],17)],1)]
    actual=copy.deepcopy(examples)
    links,_,_=requirements.freeze(goal,["tank.py"],actual,[prop])
    trace=procedures.citations(goal,actual,[prop],links)
    assert [x["args"] for x in actual[2:]]==[[11,0],[13,1]]
    assert [x["expect"] for x in actual[2:]]==[0,1]
    assert trace[1]["cases"]==["case-3","case-4","rule-1"]
    assert not trace[3]["cases"] and trace[3]["sharedQuote"]==["rule-1"]
    assert not trace[0]["cases"] and trace[0]["sharedQuote"]==["rule-1"]
    assert trace[2]["cases"]==["case-1","case-2"]
    assert not any(x.get("sharedQuote") for x in procedures.citations(goal,examples,[claim("Else. "+b)]))
    assert requirements.amount_examples(b,claim(b.rstrip(".")))[1:]==(11,[([11,0],0),([13,1],1)])
    # Both directions work. Refuse wrong signs, rates, conditionals, bounds,
    # multiple quantities and superficially similar constants in another term.
    for text,formula,args in [
        ("Subtract 4 units from available.","available-4",[[4],[5]]),
        ("Add a fixed fee of 13 to cost.","cost+13",[[0],[1]])]:
        q=claim(text,formula,["available" if "available" in text else "cost"])
        assert [p for p,v in requirements.amount_examples(text,q)[-1]]==args
    for q in [claim(c),claim(b,"capacity-load+11"),claim(b,"capacity-load-12"),claim(b,"load-capacity-11"),
              claim(b,"capacity-load*11"),claim(b,"capacity-load-(11 if capacity>0 else 0)"),
              claim(b,"capacity-load-11+capacity"),dict(prop,ranges=[[30,100],None])]:
        assert not requirements.amount_examples(b,q)
    for text in [b.replace("11","12"),b.replace("11","11.6"),b.replace("11","11,000"),
                 b.replace("11","-11"),b.replace("reserve","reserve per day"),"Do not "+b,"Maybe "+b,
                 b.replace("reserve","reserve if possible"),b.replace("reserve","reserve only at night"),
                 b.replace("reserve","reserve and 4 litres"),b.replace("reserve","reserve or a charge")]:
        assert not requirements.amount_examples(text,claim(text)),text
    copy_rows=copy.deepcopy(examples)
    assert not requirements.freeze(goal,["tank.py"],copy_rows,[prop],permit_growth=False)[0] and len(copy_rows)==2
    wrong=copy.deepcopy(examples)+[dict(examples[0],id="case-3",args=[11,0],expect=2)]
    links,_,gaps=requirements.freeze(goal,["tank.py"],wrong,[prop])
    assert len(wrong)==3 and not links and any("fixed amount" in x for x in gaps)
    for text in ["Add 10 examples to the manual.","Don't add 10 to cost.","Add 10 to tax.","Add 10 percent to cost.",
                 "In data.js add 10 to cost.","Add about 10 to cost."]:
        assert not requirements.amount_examples(text,claim(text,"cost+10",["cost"]))
    print("PASS · fixed amounts with independent integer values, scoped multi-sentence quotations, bounds and ambiguity")

    parts=["Declare measure(a, b) in math.js.","In app.js clicking #go calls the function and displays the number in #out.",
           "Prepend one li containing only the result to #totals and keep the newest three, including duplicates.",
           "Persist that list after reload."]
    js=claim("Calculate the difference.","a-b",["a","b"])
    js.update(file="math.js",call="measure",language="js")
    fill=lambda a,b:[["fill","#a",str(a)],["fill","#b",str(b)],["click","@Go"]]
    controls=fill(5,1)+fill(10,2)+fill(12,6)+fill(3,1)
    history=dict(kind="web",id="case-1",file="index.html",steps=controls,check=["text","#totals"],expect="2 6 8")
    result=dict(history,id="case-2",steps=fill(12,6),check=["text","#out"],expect="6")
    def compile_rows(items,words=parts,props=(js,)):
        return list(requirements.row_plans(words,["index.html","math.js","app.js"],{"index.html":items},props))
    for bad in [dict(result,expect="5"),dict(result,check=["text","#wrong"]),
                dict(result,steps=fill(13,7)),dict(result,steps=fill(5,2))]:
        assert not compile_rows([history,bad])
    assert not compile_rows([history,result],props=())
    assert not compile_rows([history,result],props=(js,dict(js,id="rule-2")))
    assert not compile_rows([history,result,dict(history,steps=controls+[["reload"]],expect="8 6 2")])
    assert not compile_rows([dict(history,steps=controls+[["click","@Save"]]),result])
    assert not compile_rows([history,result],[*parts[:2],parts[2].replace("one li containing only the result","the results"),parts[3]])
    yes=compile_rows([history,result])[0]
    assert yes[1:4]==("index.html","#totals li",[3])
    assert yes[4][0][1]==[2,6,8] and len(yes[4])==2
    alt= yes[4][1][1]
    assert alt!=sorted(alt) and alt!=sorted(alt,reverse=True)
    try:trials.validate(dict(file="index.html",basis="Prepend",steps=[],check=["rowTexts","#totals li"],expect=True),
                        "Prepend each integer.",{"index.html"},["index.html"])
    except Refused:pass
    else:raise AssertionError("A designer supplied a host-only row operation.")
    for clause in (parts[1].replace("the function","add(a, b)"),parts[1].replace("the function","measure(b, a)"),
                   "On other.html clicking #go calls measure(a, b) and displays the number in #out."):
        assert not compile_rows([history,result],[parts[0],clause,*parts[2:]])
    assert compile_rows([history,result],[parts[0],parts[1].replace("the function","measure(a, b)"),*parts[2:]])
    formatted=dict(history,check=["text","#totals li:first-child"],expect="$2")
    assert not compile_rows([history,result,formatted])
    assert not compile_rows([history,result],[*parts,"Display every entry with a dollar sign."])
    assert "text" in requirements.undetected_orders([1,12,2])
    assert "number" not in requirements.undetected_orders([1,12,2])
    changed=requirements.varied_sequence(controls,[3,2,12,1],3)
    assert changed and not requirements.undetected_orders(changed[1]).intersection(requirements.undetected_orders([1,12,2]))
    print("PASS · row boundaries require scoped field, output, arithmetic and journey evidence")


def row_checks(home):
    """An ascending history happens to satisfy every old expectation."""
    from types import SimpleNamespace
    h=home/".hermes"
    h.mkdir(exist_ok=True)
    db=Store(h)
    f=Reader()
    goal=("Build an offline log. Prepend each integer to #totals as a separate li and keep the newest three entries. "
          "Persist the list on reload.")
    steps=sum(([["fill","#amount",v],["click","#add"]] for v in "4862"),[])
    cases=[dict(file="index.html",steps=steps+end,check=["text","#totals"],expect="2 6 8",
        basis="newest three entries" if not end else "Persist the list on reload") for end in ([],[["reload"]])]
    html="""<!doctype html><title>List</title><h1>Totals</h1><input id="amount"><button id="add">Append</button><ol id="totals"></ol><script>
const list=document.querySelector('#totals');
let saved=JSON.parse(localStorage.rows||'[]');
function show(){
 list.replaceChildren();
 for(const value of saved){
 const row=document.createElement('li');row.textContent=value;list.append(row);
 }
}
document.querySelector('#add').onclick=()=>{
 saved=[document.querySelector('#amount').value,...saved].slice(0,3);
 localStorage.rows=JSON.stringify(saved);show();
};show();</script>"""
    sorted_html=html.replace("value of saved","value of saved.slice().sort()")
    f.answers.update(catchup=dict(fact="Start empty."),
        research=dict(plan="Use #amount, #add and an ordered list #totals.",markers=["totals"]),
        design=dict(review="Check overflow and ordering.",counterexample="Sorting can preserve a sample.",blocking=False),
        tests=dict(tests=cases,limits=[]),build=dict(files={"index.html":sorted_html}),
        correct=dict(files={"index.html":html}),
        review=dict(specification=dict(summary="Inspected the final list.",violations=[],suggestions=[]),
                    standards=dict(summary="All changes in one file.",violations=[],suggestions=[]),limits=[]))
    chat=lambda cmd:Flow(h,"rows",f).command(cmd)
    message=chat("autopilot project "+goal+"\nFiles: index.html")
    v,s=db.load("rows")
    assert v and v["phase"]=="decision",(message[:980],v and v["phase"],v and v.get("attention"))
    suite=v["testSuite"]
    extra=[c for c in suite["cases"] if c["check"][0]=="rowTexts"]
    assert len(extra)==4 and extra[0]["expect"]==["2","6","8"]
    assert [c["steps"][-1]==["reload"] for c in extra]==[False,True,False,True]
    first,second=[r["examples"] for r in v["trialDrafts"]]
    assert set(first["failed"])=={c["id"] for c in extra[2:]} and first["passed"]==4,first
    assert second["passed"]==second["total"]==6 and second["suite"]==first["suite"]==v["testSuite"]["sha256"]
    receipt=v["reports"][-1]["features"][0]
    assert receipt["outcome"]==receipt["controls"]=="TESTED" and receipt["coverage"]["replays"]==2,receipt
    assert receipt["native"]["passed"]==6 and receipt["native"]["skipped"]==0
    stub=SimpleNamespace(s=s,core=SimpleNamespace(data=h/"plugin-data/frostbolt"))
    for rows in ("[saved.join(' ')]","saved.length===3?[saved[0]+' '+saved[1],saved[2],'\\u00a0']:saved"):
        wrong={"index.html":html.replace("value of saved","value of "+rows)}
        result=trials.execute(stub,suite,wrong,trials.digest(wrong))
        assert [c["status"] for c in result["checks"]]==["TESTED"]*2+["VIOLATION"]*4,result
    chat("stop "+v["code"])
    print("PASS · wrong sorting caught and repaired before fresh QA. Both one-row collapse and regrouped text failed in Chromium.")

if __name__=="__main__":
    unit()
    quote_checks()
    with tempfile.TemporaryDirectory(prefix="fb-requirements-") as tmp:
        os.environ["HOME"]=str(Path(tmp).resolve())
        execute(Path.home())
        row_checks(Path.home())
