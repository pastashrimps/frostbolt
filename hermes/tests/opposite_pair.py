"""Signed comparisons supplement a verified pair. No subject program or custom checker."""
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frostbolt import trials,requirements,procedures

A,B="stages.py","lib/clock.js"
BOTH="In "+A+" and "+B+" implement the same function minutes(first, second) with identical integer results."
RULE="Count negative durations as zero, then add the two values."
GOAL=BOTH+" "+RULE
def case(i,path,x,y):
    return dict(kind="py" if path==A else "js",id="case-"+str(i),file=path,call="minutes",
                args=[x,y],expect=max(0,x)+max(0,y),basis=RULE)
src=[case(1,A,5,2),case(2,A,-1,-5),case(3,B,2,-1),case(4,B,0,3)]
request=dict(properties=[dict(file=file,call="minutes",basis=basis,parameters=["first","second"],
    rule="max(0,first)+max(0,second)") for file,basis in ((A,RULE),(B,BOTH))])
rules,issues=trials.designer_rules(dict(files=[A,B]),[A,B],GOAL,src,request,share=True)
assert len(rules)==2 and all("expression" in r for r in rules)
def run(goal=GOAL,original=src,models=rules,permit=True):
    rows=deepcopy(original)
    frozen=deepcopy(models)
    links,notes,limits=requirements.freeze(goal,[A,B],rows,models,permit_growth=permit)
    assert rows[:len(original)]==original and frozen==models
    return [c for c in rows if c.get("args") in ([5,-5],[-5,5])],links,rows,limits
def test():
    extra,links,rows,_=run()
    assert len(extra)==4
    assert {(r["file"],*r["args"],r["expect"]) for r in extra}=={(k,x,-x,5) for k in (A,B) for x in (5,-5)}
    assert all(r["basis"]==BOTH and r["derived"] for r in extra)
    trace=procedures.citations(GOAL,rows,rules,links)
    assert set(x["id"] for x in extra)<=set(trace[0]["cases"])
    assert not set(x["id"] for x in extra)&set(trace[1]["cases"])
    assert len(run(original=[*src,case(5,B,5,-5)])[0])==4
    assert len(run(models=rules[::-1])[0])==4
    print("PASS · two signed examples per language, existing inputs deduplicated and direct contract citations")
    for goal in [BOTH.replace('integer results','integer results up to 1000'),GOAL+" "+BOTH,
            GOAL+" Use only positive durations.",GOAL+" The languages can differ for negative values.",
            GOAL+" Except when a field is zero.",GOAL.replace("first, second","second, first"),
            GOAL.replace("identical integer results","approximately matching results"),RULE]:
        assert not run(goal=goal)[0],goal
    restricted=[src[0],case(2,A,1,-5),*src[2:]]
    active,_=trials.designer_rules(dict(files=[A,B]),[A,B],GOAL,restricted,request,share=True)
    for clause in ("First >= 0.", "First must never be negative.", "Only second can be negative."):
        signed=GOAL+" "+clause
        filtered,issues=trials.designer_rules(dict(files=[A,B]),[A,B],signed,restricted,request,share=True)
        assert not filtered and any("limits some inputs" in x for x in issues)
        assert not run(signed,restricted,active)[0]
    assert not run(permit=False)[0]
    assert not run(models=rules[:1])[0]
    assert not run(original=[*src,case(5,B,5,2)|dict(expect=99)])[0]
    for edit in (dict(parameters=["x","y"]),dict(expression=["+","x0","x1"]),
                 dict(ranges=[[-9,9],None]),dict(methods=[]),dict(kind="table"),
                 dict(language="py"),dict(rule_examples=[dict(args=[5,-5],expect=999)])):
        assert not run(models=[rules[0],dict(rules[1],**edit)])[0],edit
    assert not run(models=[dict(r,rule_examples=[]) for r in rules])[0]
    print("PASS · ambiguous, disabled, bounded, conflicting or missing models do not supply contrasts")
    filler=[dict(kind="text",file="note.md",basis=RULE,op="contains",text=str(i),expect=True,id="case-"+str(i))
            for i in range(5,33)]
    with patch.object(requirements,'MAX_EXTRA',7):
        extra,links,rows,limits=run(original=src+filler)
        assert not extra and len(rows)==36 and any("both signed" in t for t in limits)
    print("PASS · insufficient capacity keeps all existing checks and records the gap")
if __name__=="__main__":test()
