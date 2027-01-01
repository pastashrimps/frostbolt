"""Freeze one exact-integer browser path only with direct, corroborated observations."""
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frostbolt import contracts,procedures,requirements,trials

FILES=["fees.py","lib/fees.js","screen.js","quote.html"]
PAIR="In fees.py and lib/fees.js implement the same function total(base, fee) with identical integer results."
SCOPE="In fees.py all inputs are integers."
RULE="Return the base plus the fee."
FIELDS="Provide two labeled integer fields #base and #fee."
ACTION="In screen.js clicking #bill calls the function and displays only the number in #cost."
STATUS="Display EmptyCart in #summary for a zero result and Payable otherwise."
GOAL=" ".join([PAIR,SCOPE,RULE,FIELDS,ACTION,STATUS])
REQUEST=dict(properties=[dict(file=f,call="total",parameters=["base","fee"],rule="base+fee",basis=RULE)
                         for f in FILES[:2]])
CALLS=[dict(kind=lang,file=f,call="total",args=[a,b],expect=a+b,basis=RULE)
       for lang,f in zip(("py","js"),FILES) for a,b in ((5,7),(0,0))]


def check(a,b,target,value):
    return dict(kind="web",file=FILES[3],basis=ACTION if target=="#cost" else STATUS,
                steps=[["fill","#base",str(a)],["fill","#fee",str(b)],["click","#bill"]],
                check=["text",target],expect=value)


NORMAL=[check(5,7,"#cost","12"),check(5,7,"#summary","Payable"),check(0,0,"#summary","EmptyCart")]
ORIGINAL=[dict(row,id="case-"+str(i)) for i,row in enumerate(CALLS+NORMAL,1)]
RULES,gaps=trials.designer_rules(dict(files=FILES),FILES,GOAL,ORIGINAL,REQUEST,share=True)
assert not gaps and len(RULES)==2 and all(r["precision_examples"] for r in RULES)


def plan(goal=GOAL,original=ORIGINAL,rules=RULES,files=FILES,allow=True):
    rows=deepcopy(original)
    before=deepcopy(rules)
    links,notes,limits=requirements.freeze(goal,files,rows,rules,permit_growth=allow)
    assert rows[:len(original)]==original and before==rules
    added=[c for c in rows if c.get("derived") and c["kind"]=="web"
           and any(a[0]=="fill" and len(a[2])>12 for a in c["steps"])]
    return added,rows,links,notes,limits


def test():
    added,rows,links,notes,limits=plan()
    assert len(added)==2 and added==rows[-2:]
    assert plan()==(added,rows,links,notes,limits)
    expected=[check(contracts.JS_SAFE,2,"#cost","9007199254740993"),
              check(contracts.JS_SAFE,2,"#summary","Payable")]
    for row,template in zip(added,expected):
        assert row==dict(template,id=row["id"],derived=True)
        assert row["id"]=="case-"+str(rows.index(row)+1)
        trials.validate({k:row[k] for k in ("basis","file","steps","check","expect")},GOAL,FILES,FILES)
    assert str(int(float(added[0]["expect"])))!=added[0]["expect"]
    trace=procedures.citations(GOAL,rows,RULES,links)
    assert all(q["id"] in t["cases"] for q,t in zip(added,trace[-2:]))
    assert all(q["id"] not in t["quoted"] for q,t in zip(added,trace[-2:]))
    assert all(q in procedures.procedure_cases(dict(cases=rows,obligations=RULES)) for q in added)
    assert any("one input combination" in msg for msg in limits)
    old=[{k:v for k,v in rule.items() if k!="precision_examples"} for rule in RULES]
    assert plan(rules=old)[1]==rows[:-2]
    assert not plan(allow=False)[0]
    assert not plan(files=FILES+["other.htm"])[0]
    for goal in (GOAL+" "+ACTION,GOAL+" "+STATUS,GOAL.replace(SCOPE,""),
                 GOAL.replace("integer fields","numeric fields"),GOAL.replace("#base and #fee","#fee and #base"),
                 GOAL.replace("only the number","the rounded number"),GOAL.replace("the function","other"),
                 GOAL.replace("zero result","zero fee"),GOAL.replace("Payable otherwise","Payable when positive")):
        assert not plan(goal)[0],goal
    for suffix in ("Use thousands separators.","Render in scientific notation.","Fields are 0–1000.",
                   "Restrict #fee to 8.","A field accepts 5 digits.","Inputs may not exceed 99.",
                   "Fields are under 1000.","First field accepts no more than 99.","Keep the form to 999.",
                   "Display huge results as Infinite.","Use a grouped number.","Use #send for large sums.",
                   "If the answer is large, hide it.","Use a currency prefix.","Round every number."):
        assert not plan(GOAL+" "+suffix)[0],suffix
    for rows0 in (ORIGINAL[:-1],ORIGINAL[:5]+ORIGINAL[6:],ORIGINAL[:4]+ORIGINAL[5:],
                  [*ORIGINAL,dict(ORIGINAL[4],expect="10")],[*ORIGINAL,dict(ORIGINAL[6],expect="Payable")],
                  [*ORIGINAL,dict(ORIGINAL[0],expect=0)],ORIGINAL[1:],
                  [dict(ORIGINAL[0],args=[7,5]),*ORIGINAL[1:]],
                  [*ORIGINAL[:4],dict(ORIGINAL[4],basis=RULE),*ORIGINAL[5:]]):
        assert not plan(original=rows0)[0],rows0
    for edit in (dict(ranges=[[0,99],None]),dict(expression=["-","x0","x1"]),
                 dict(precision_examples=[]),dict(precision_examples=[dict(args=[1,2],exact="3")]),
                 dict(basis="Unknown rule.")):
        assert not plan(rules=[RULES[0],dict(RULES[1],**edit)])[0],edit
    for field,value in (("exact","9007199254740992"),("args",[float(contracts.JS_SAFE),2])):
        wrong=deepcopy(RULES)
        for r in wrong:r["precision_examples"][0][field]=value
        assert not plan(rules=wrong)[0]
    assert not plan(rules=RULES[:1])[0]
    # Leave one free slot. No previous test can move or be evicted to admit half the pair.
    filler=[dict(kind="text",file="readme.md",id="case-"+str(i),basis=RULE,op="has",needle=str(i),expect=True)
            for i in range(len(ORIGINAL)+1,33)]
    padded=ORIGINAL+filler
    baseline=plan(original=padded,rules=old)[1]
    with patch.object(requirements,"MAX_EXTRA",len(baseline)-len(padded)+1):
        skipped,retained,_,_,gaps=plan(original=padded)
        assert not skipped and retained==baseline and any("No room for both the exact" in x for x in gaps)
    print("PASS · exact browser digits and status, direct evidence, replay, budgets, scope and conflicting examples")


if __name__=="__main__":test()
