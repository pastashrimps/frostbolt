"""Two pre-build drafts can have different extrema. Old probes must survive with the same rule."""
from pathlib import Path
import sys,copy
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frostbolt import trials,contracts,assist
from frostbolt.store import Refused

BASIS="Return the combined count of both queues capped by capacity."
FORM=dict(file="count.py",call="place",parameters=["short","long","seats","spares"],
          basis=BASIS,rule="min(short + long, seats + spares)")
def suite(inputs):
    rows=[dict(kind="py",file=FORM["file"],call="place",args=args,basis=BASIS,
               id="case-"+str(i),expect=min(sum(args[:2]),sum(args[2:]))) for i,args in enumerate(inputs,1)]
    rule=dict(contracts.validate(FORM,BASIS,rows),id="rule-1")
    return dict(cases=rows,obligations=[rule])
def rejects(fn,*args):
    try:fn(*args)
    except Refused:return
    raise AssertionError("An invalid extension was accepted")
def compare(old,new):
    flow=SimpleNamespace(view=dict(plans=[dict(testSuite=old)],testSuite=new),log=lambda *args:None)
    assist.confirm_extension(flow)
def points(s):
    return {tuple(x["args"]):x["expect"] for x in s["rule_examples"]}

def run():
    X=[[5,3,7,1],[2,6,2,4]]
    Y=X+[[12,8,1,3]]
    before,after=suite(X),suite(Y)
    prev,add=before["obligations"],after["obligations"]
    protected=copy.deepcopy(before)
    prevmap,nextmap=points(prev[0]),points(add[0])
    assert set(prevmap)-set(nextmap) and set(nextmap)-set(prevmap)
    rejects(compare,before,after)
    n=trials.retain_rule_inputs(prev,add)
    assert before==protected and points(add[0])=={**prevmap,**nextmap}
    assert n==len(set(prevmap)-set(nextmap)) and n>0
    assert add[0]["rule_examples"][:len(prevmap)]==prev[0]["rule_examples"]
    compare(before,after)
    assert add[0]["links"]==["case-1","case-2","case-3"]
    assert len(add[0]["rule_examples"])<=32
    assert trials.retain_rule_inputs(prev,copy.deepcopy(prev))==0
    print("PASS · prior and current extrema in one set, stable order, unchanged first proposal")
    for field,value in (("call","other"),("file","other.py"),("basis","Other requirement."),
                        ("methods",["Hypothesis"]),("expression",["+", "x0", "x2"]),
                        ("ranges",[[0,1],None,None,None]),("language","js")):
        q=suite(Y)
        q["obligations"][0][field]=value
        rejects(trials.retain_rule_inputs,prev,q["obligations"])
        rejects(compare,before,q)
    for op in ("missing","stale","empty","conflict","bool","wrong-shape","outside","over","duplicate"):
        q=suite(Y)
        group=q["obligations"]
        t=group[0]
        item=t["rule_examples"][0]
        if op=="missing":group.clear()
        elif op=="stale":t["kind"]="other"
        elif op=="empty":item.clear()
        elif op=="conflict":item["expect"]+=1
        elif op=="bool":item["expect"]=False
        elif op=="wrong-shape":item["args"]=[]
        elif op=="outside":item["args"][0]=10**12
        elif op=="over":t["rule_examples"]*=3
        elif op=="duplicate":group.append(copy.deepcopy(t))
        rejects(trials.retain_rule_inputs,prev,group)
    for flaw in ("input","case","no-growth","method"):
        q=copy.deepcopy(after)
        if flaw=="input":q["obligations"][0]["rule_examples"].pop(0)
        elif flaw=="case":q["cases"][0]["expect"]+=1
        elif flaw=="no-growth":q["cases"].pop()
        elif flaw=="method":q["obligations"][0]["methods"].pop()
        rejects(compare,before,q)
    assert protected==before
    print("PASS · stale scope, missing cases, changed formula, domain, method or input, bad type and unbounded additions refused")

if __name__=="__main__":run()
