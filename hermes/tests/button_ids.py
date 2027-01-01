"""Named button examples and explicit IDs must remain separate browser cases."""
from copy import deepcopy
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frostbolt import contracts, requirements, trials

PAGE="desk.htm"
FILES=[PAGE,"calc.js","panel.js"]
DECLARE="Declare due(total, paid) in calc.js."
HEADER="In calc.js and calc.py implement the same function due(total, paid) with identical integer results."
RETURN="Return the balance when payment is deducted."
FIELDS="Provide two labeled integer fields #total and #paid."
SHOW="In panel.js clicking #CheckDue calls the function and displays only the number in #due."
STATE="Display Even in #flag for a zero result and Owing otherwise."
RESET="Clicking #wipe sets all two fields to 0 and empties #due and #flag."
GOAL="\n".join([DECLARE,"Return total minus paid.",FIELDS,SHOW,STATE,RESET])
DUAL="\n".join([HEADER,RETURN,FIELDS,SHOW,STATE,RESET])


def calls(lang,basis):
    return [dict(file="calc."+lang,kind=lang,call="due",basis=basis,args=[a,b],expect=a-b,id=lang+str(a))
            for a,b in [(9,3),(5,5)]]


def rule(lang,basis,goal,items):
    raw=dict(file="calc."+lang,call="due",parameters=["total","paid"],basis=basis,rule="total-paid")
    return dict(contracts.validate(raw,goal,items),id="rule-"+lang,expect="Match the reviewed rule.")


def example(a,b,target,expected,basis):
    steps=[["fill","#total",str(a)],["fill","#paid",str(b)],["click","@CheckDue"]]
    if basis==RESET:steps.append(["click","@Wipe"])
    return dict(kind="web",file=PAGE,basis=basis,steps=steps,
                check=["value" if target=="#total" else "text",target],expect=expected)


WEB=[example(9,3,"#due","6",SHOW),example(9,3,"#flag","Owing",STATE),
     example(5,5,"#flag","Even",STATE),example(9,3,"#due","",RESET),example(9,3,"#total","0",RESET)]
JS=calls("js","Return total minus paid.")
RULE=rule("js",JS[0]["basis"],GOAL,JS)
PAIR=calls("py",RETURN)+calls("js",HEADER)
RULES=[rule("py",RETURN,DUAL,PAIR),rule("js",HEADER,DUAL,PAIR)]


def plan(web=WEB,goal=GOAL,files=FILES,cases=JS,rules=(RULE,),grow=True):
    rows,props=deepcopy((cases+web,rules))
    for n,r in enumerate(rows,1):r["id"]="case-"+str(n)
    before=deepcopy(rows)
    links,notes,gaps=requirements.freeze(goal,files,rows,props,permit_growth=grow)
    assert rows[:len(before)]==before and rules==props
    direct=[r for r in rows[len(before):] if r["kind"]=="web" and any(
        s[0]=="click" and s[1].startswith("#") for s in r["steps"])]
    evidence=[m for m in links if m["method"].endswith(" by ID")]
    assert {k for m in evidence for k in m["ids"]}=={r["id"] for r in direct}
    for row in direct:
        assert row["derived"] and not any(a[0]=="click" and a[1].startswith("@") for a in row["steps"])
        assert trials.validate({k:row[k] for k in ("file","basis","steps","check","expect")},goal,files,files)
    return direct,notes,gaps


def dual(**changes):
    return plan(**dict(dict(goal=DUAL,files=FILES+["calc.py"],cases=PAIR,rules=RULES),**changes))[0]


def test():
    direct,notes,gaps=plan()
    assert not gaps and any("accessible names" in n for n in notes)
    assert [(r["check"],r["expect"]) for r in direct]==[
        (["text","#due"],"6"),(["text","#flag"],"Owing"),(["text","#due"],"0"),(["text","#flag"],"Even"),
        (["value","#total"],"0"),(["value","#paid"],"0"),(["text","#due"],""),(["text","#flag"],"")]
    assert all(r["steps"][-1]==["click","#CheckDue"] for r in direct[:4])
    assert all(r["steps"]==direct[0]["steps"]+[["click","#wipe"]] for r in direct[4:])
    assert len(plan(WEB+[example(5,5,"#due","0",SHOW)])[0])==8
    assert not plan(grow=False)[0] and not plan(WEB+direct)[0]
    # Simultaneously retain both genuine property quotes and verify the common rule.
    assert len(dual())==8
    assert not dual(goal=DUAL+"\nHide #due when it is zero.")
    assert not dual(goal=DUAL.replace("identical integer results","similar values"))
    assert not dual(rules=[RULES[0],dict(RULES[1],basis=STATE)])
    assert not dual(rules=[RULES[0],dict(RULES[1],expression=["max",0,RULES[1]["expression"]])])
    assert not dual(rules=[RULES[0],dict(RULES[1],ranges=[[0,9],None])])
    assert not dual(cases=PAIR+[dict(PAIR[0],file="other.py")])
    assert not plan(files=FILES+["other.html"])[0]
    assert not plan(rules=[])[0] and not plan(cases=[JS[0],dict(JS[1],expect=1)])[0]
    assert not plan(WEB+[dict(WEB[0],steps=[],check=["visible","@CHECKDUE"],expect=False)])[0]
    with patch.object(trials,"validate",side_effect=trials.Refused("unsupported generated selector")):
        assert not plan()[0]
    for goal in [GOAL+"\nUse #checkdue too.",GOAL+"\n"+SHOW,GOAL+"\n"+RESET,
                 GOAL.replace("clicking #CheckDue","optionally clicking #CheckDue"),
                 GOAL.replace("sets all","never sets all"),GOAL.replace("#wipe","#clear"),
                 GOAL.replace("labeled ",""),GOAL.replace("all two","all three"),
                 GOAL.replace("the number","a formatted number"),GOAL+"\nNever clear #flag."]:
        assert not plan(goal=goal)[0],goal
    for i in (0,1,2):
        assert not plan(WEB[:i]+WEB[i+1:])[0]
    assert not plan(WEB[:3])[0]
    for i,change in [(0,dict(expect="7")),(1,dict(basis=SHOW)),(2,dict(expect="Owing")),
                     (3,dict(expect="still set")),(4,dict(expect="1")),(3,dict(check=["text","#due span"])),
                     (1,dict(excludeText="Even")),(2,dict(check=["contains","#flag"]))]:
        changed=deepcopy(WEB)
        changed[i].update(change)
        assert not plan(changed)[0],change
    for wrong in ["@Check Due","@CheckDueNow","@CheckDue ","@Wipe","@CheckDue!","#CheckDue","@СheckDue"]:
        changed=deepcopy(WEB)
        for r in changed:r["steps"][2][1]=wrong
        assert not plan(changed)[0],wrong
    for wrong in ["@CHECKDUE","#CheckDue","@Other"]:
        changed=deepcopy(WEB)
        changed[2]["steps"][2][1]=wrong
        assert not plan(changed)[0],wrong
    # Two existing label checks consume the first two slots. Add all eight ID cases or none.
    padding=[dict(WEB[0],steps=[],check=["text","#idle"+str(i)]) for i in range(25)]
    with patch.object(requirements,"MAX_EXTRA",9):
        added,_,gaps=plan(WEB+padding)
        assert not added and any("button ID checks" in g for g in gaps)
    with patch.object(requirements,"MAX_EXTRA",10):
        assert len(plan(WEB+padding)[0])==8
    print("PASS · distinct name and ID paths, verified formulas, all outputs, conflicts, selectors and budgets")


if __name__=="__main__":test()
