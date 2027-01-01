"""Only a declared two-language contract can project an integer property."""
from pathlib import Path
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frostbolt import trials,requirements,procedures
FILES=["count.py","lib/count.js","desk.js","index.html"]
PAIR="In lib/count.js and count.py implement the same function extra(needed, vacant) with identical integer results."
RULE="Return the number left when available seats are filled."
DOC=" ".join([PAIR,RULE,"Use two labeled integer fields #needed and #vacant.",
              "In desk.js clicking #go calls the function and displays only the number in #left.",
              "Display Free in #status for a zero result and Full otherwise."])
def task(file):
    return dict(file=file,call="extra",basis=RULE,parameters=["needed","vacant"],rule="max(0,needed-vacant)")
def case(k,lang,a,b):
    return dict(id="case-"+str(k),kind=lang,file=FILES[int(lang=="js")],call="extra",args=[a,b],expect=max(0,a-b),basis=RULE)
CASES=[case(1,"py",5,3),case(2,"py",2,2),case(3,"js",4,6),case(4,"js",7,6)]
def journey(k,a,b,control,value):
    return dict(id="case-"+str(k),file="index.html",kind="web",basis=RULE,
        steps=[["fill","#needed",str(a)],["fill","#vacant",str(b)],["click","#go"]],check=["text",control],expect=value)
WEB=[journey(5,5,3,"#left","2"),journey(6,5,3,"#status","Full"),journey(7,4,6,"#status","Free")]
def derive(goal=DOC,items=CASES,props=None,share=True,files=FILES):
    prop=dict(properties=deepcopy([task(files[0])] if props is None else props))
    backup=deepcopy((items,prop))
    rules,gaps=trials.designer_rules(dict(files=files),files,goal,items,prop,share=share)
    assert (items,prop)==backup
    return rules
def derived(*args,**kw):return [t for t in derive(*args,**kw) if t.get("shared_from")]
def test():
    for owner in FILES[:2]:
        rules=derive(props=[task(owner)])
        assert len(rules)==2
        first,second=rules
        assert first["file"]==owner and second["file"]!=owner
        assert second["expression"]==first["expression"]
        assert second["shared_from"]==first["id"] and second["shared_clause"]==0
        for r in rules:
            assert r["methods"]==(["Hypothesis","Z3","Lean"] if r["language"]=="py" else ["Hypothesis"])
            assert r["links"]==[i["id"] for i in CASES if i["file"]==r["file"]]
        rows=deepcopy(CASES+WEB)
        links,notes,limits=requirements.freeze(DOC,FILES,rows,rules)
        trace=procedures.citations(DOC,rows,rules,links)
        assert {"rule-1","rule-2"}<=set(trace[0]["cases"]) and all(x in trace[0]["cases"] for x in ["case-1","case-3"])
        assert any("unlimited integer precision" in x for x in limits)
        assert any("reuse the integer rule" in x for x in notes)
        assert any(x.get("check")==["text","#left"] and x["expect"]=="0" and x.get("derived") for x in rows)
        for suffix in (" Show no number when it is zero.", " Hide #left when empty.", " If the result is zero, write a dash."):
            other=deepcopy(CASES+WEB)
            requirements.freeze(DOC+suffix,FILES,other,rules)
            assert not any(x.get("kind")=="web" and x.get("derived") and x["check"][0]=="text" for x in other)
            assert [x["check"][1] for x in other if x.get("check",[""])[0]=="labeled"]==["#needed","#vacant"]
    print("PASS · two files, both rule directions, language-specific methods, same-action zero display, shared-formula limits")
    assert not derived(share=False)
    assert not derived(items=CASES[:-1])
    assert not derived(items=[*CASES[:3],dict(CASES[2],id="case-4")])
    assert not derived(items=[*CASES[:3],dict(CASES[-1],expect=101)])
    assert not derived(items=[*CASES[:3],dict(CASES[-1],expect=True)])
    assert not derived(items=[*CASES[:3],dict(CASES[-1],args=[4])])
    assert not derived(items=[*CASES,dict(CASES[-1],id="case-5",file="desk.js")])
    assert not derived(props=[task(f) for f in FILES[:2]])
    assert not derived(props=[task("count.py"),{}])
    assert not derived(props=[dict(task("count.py"),ranges=[[0,20],None])])
    assert not derived(props=[dict(task("count.py"),rule="needed+vacant")])
    for phrase,value in [
        ("identical integer results","similar values"),("identical integer results","the same rounded results"),
        ("the same function","different functions"),("the same function","optionally the same function"),
        ("implement","do not implement"),("count.py","other.py"),("lib/count.js","count.js"),
        ("extra(needed, vacant)","extra(vacant, needed)"),("extra(needed, vacant)","extra(n, m)"),
        ("extra(needed, vacant)","extra()"),("lib/count.js","lib/count.ts"),("integer results.","integer results for small values.")]:
        assert not derived(DOC.replace(phrase,value)),value
    for other in (PAIR, "Use extra(vacant, needed) in count.py.", "Except during setup.", "Never test the Python version.",
                  "Use a different rule in JavaScript.", "JS may differ at the boundary.", "Return zero in lib/count.js if both are zero.",
                  "The vote is optional.", "Both results are approximate.", "Use a non-integer fallback."):
        assert not derived(DOC+" "+other),other
    print("PASS · mismatched, underspecified, ambiguous, conflicting, optional and out-of-scope projections suppressed")
if __name__=="__main__":test()
