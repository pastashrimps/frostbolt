"""Zero and nonzero ID paths must stand alone when a retry preserves named clicks."""
from copy import deepcopy
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from precision_display import CALLS, FIELDS, GOAL, NORMAL, RULES, check, plan
from frostbolt import requirements,procedures

LABELS=FIELDS
RESET="Clicking #wipe sets all two fields to 0 and empties #cost and #summary."
BRIEF=GOAL.replace("EmptyCart","Even")+" "+RESET
DIRECT=[*deepcopy(NORMAL),check(0,0,"#cost","0")]
for row in DIRECT:
    row["basis"]=row["basis"].replace("EmptyCart","Even")
    if row["expect"]=="EmptyCart":row["expect"]="Even"
CLEAR=dict(DIRECT[0],basis=RESET,expect="",steps=DIRECT[0]["steps"]+[["click","#wipe"]])
NAMES={"#bill":"@Bill","#wipe":"@Wipe"}


def named(row):
    return dict(row,steps=[["click",NAMES[s[1]]] if s[0]=="click" else s[:] for s in row["steps"]])


ALIASES=[named(DIRECT[0]),named(DIRECT[1]),dict(named(DIRECT[2]),steps=[["click","@Bill"]]),named(CLEAR)]
ALIASES.append(dict(ALIASES[0],basis=LABELS,steps=[["viewport",390,844],*ALIASES[0]["steps"]],
                    check=["fits","body"],expect=True))


def run(named_rows=ALIASES,ids=(*DIRECT,CLEAR),goal=BRIEF,rules=RULES,grow=True,pad=0):
    extra=[dict(kind="text",op="has",needle=str(i),expect=True,file="notes.txt",basis=LABELS) for i in range(pad)]
    src=[dict(c,id="case-"+str(i)) for i,c in enumerate([*CALLS,*named_rows,*ids,*extra],1)]
    return plan(goal,src,rules,allow=grow)


def test():
    large,rows,links,_,_=run()
    assert large==rows[-2:] and [r["expect"] for r in large]==["9007199254740993","Payable"]
    assert large[0]["steps"]==large[1]["steps"] and large[0]["steps"][-1]==["click","#bill"]
    assert all(x["steps"]==a["steps"] for x,a in zip(rows[len(CALLS):],ALIASES))
    trace=procedures.citations(BRIEF,rows,RULES,links)
    for row in large:
        claim=next(t for t in trace if t["text"]==row["basis"])
        assert any(m["ids"]==[row["id"]] for m in claim["methods"])
    assert len(run(ids=DIRECT)[0])==2
    assert len(run(named_rows=ALIASES[:3],ids=DIRECT,goal=BRIEF.removesuffix(" "+RESET))[0])==2
    assert len(run(named_rows=[])[0])==2
    assert not run(ids=[])[0]
    for i in range(4):
        assert not run(ids=DIRECT[:i]+DIRECT[i+1:])[0],i
    assert not run(ids=[*DIRECT,dict(DIRECT[0],expect="13")])[0]
    assert not run(grow=False)[0] and not run(rules=RULES[:1])[0]
    assert not run(goal=BRIEF+" Store #Bill separately.")[0]
    assert not run(goal=BRIEF+" Store #Wipe separately.")[0]
    assert not run(goal=BRIEF+" Keep all fields under 999.")[0]
    assert not run(goal=BRIEF+" Group every three digits.")[0]
    for index,changes in [(0,dict(expect="13")),(1,dict(expect="Unpaid")),(2,dict(expect="Payable")),
              (2,dict(check=["text","#cost"],expect="0")),(2,dict(steps=[["click","@Other"]])),
              (3,dict(expect="Oops")),(3,dict(basis=LABELS)),(4,dict(expect=False)),
              (3,dict(check=["text","#unrelated"])),(3,dict(check=["value","#base"],expect="3")),
              (3,dict(check=["text","#base"])),(3,dict(check=["contains","#summary"])),
              (1,dict(check=["text","#cost"])),(1,dict(check=["text","#other"])),
              (0,dict(basis=LABELS)),(0,dict(check=["contains","#cost"])),(1,dict(excludeText="Payable"))]:
        altered=deepcopy(ALIASES)
        altered[index].update(changes)
        assert not run(named_rows=altered)[0],(index,changes)
    for change in (dict(expect="1"),dict(basis=LABELS),dict(check=["value","#cost"]),
                   dict(check=["text","#unrelated"]),dict(steps=[*DIRECT[0]["steps"],["click","#unknown"]])):
        # An invalid ID reset is disqualifying even without a named reset in the retry.
        assert not run(named_rows=ALIASES[:3],ids=[*DIRECT,dict(CLEAR,**change)])[0],change
    for name in ("@NotWipe","@Bill","@Wipe!","#wipe"):
        altered=deepcopy(ALIASES)
        altered[3]["steps"][-1][1]=name
        assert not run(named_rows=altered)[0],name
    for name in ("@BILL","@Bill!","@bIll","@Bill now","@Biӏl","@Wipe","#bill"):
        altered=deepcopy(ALIASES)
        altered[3]["steps"][-2][1]=name
        assert not run(named_rows=altered)[0],name
    altered=deepcopy(ALIASES)
    altered[0]["steps"][0][2]="6"
    assert not run(named_rows=altered)[0]
    altered=deepcopy(ALIASES)
    altered[3]["steps"][0][1]="#fee"
    assert not run(named_rows=altered)[0]
    altered=deepcopy(ALIASES)
    altered[3]["steps"][0][2]="6"
    assert not run(named_rows=altered,ids=DIRECT)[0]
    altered=deepcopy(ALIASES)
    altered[4]["steps"][-2][2]="1"
    assert not run(named_rows=altered)[0]
    limited=[{k:v for k,v in rule.items() if k!="precision_examples"} for rule in RULES]
    pad=32-len(CALLS)-len(ALIASES)-len(DIRECT)-1
    smaller=run(rules=limited,pad=pad)[1]
    with patch.object(requirements,"MAX_EXTRA",len(smaller)-32+1):
        absent,retained,_,_,gaps=run(pad=pad)
        assert not absent and retained==smaller and any("No room for both the exact" in gap for gap in gaps)
    print("PASS · independent ID-only evidence, preserved named clicks, strict aliases, status, clear, viewport and scope")


if __name__=="__main__":test()
