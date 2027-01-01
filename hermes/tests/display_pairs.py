"""Plan related visible outputs only on independently corroborated submit paths."""
import copy,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frostbolt import contracts,procedures,requirements,trials

FILES=["quantities.js","panel.js","board.htm"]
CLAIMS=["Declare delta(stock, used) in quantities.js.",
        "Return stock minus used.",
        "Provide two integer fields #stock and #used.",
        "In panel.js clicking #count calls the function and displays only the number in #net.",
        "Display Equal in #flag for a zero net and Different otherwise."]
GOAL=" ".join(CLAIMS)
CALLS=[dict(kind="js",file=FILES[0],call="delta",args=[a,b],expect=a-b,basis=CLAIMS[1],id="case-"+str(i))
       for i,(a,b) in enumerate(((7,2),(3,3)),1)]
RULE=dict(contracts.validate(dict(file=FILES[0],call="delta",parameters=["stock","used"],basis=CLAIMS[1],
                                  rule="stock-used"),GOAL,CALLS),id="rule-1")


def check(a,b,control,expected,method="text"):
    return dict(kind="web",file=FILES[2],steps=[["fill","#stock",str(a)],["fill","#used",str(b)],["click","#count"]],
                check=[method,control],expect=expected,basis=CLAIMS[3 if control=="#net" else 4])


def plan(web,goal=GOAL,rules=(RULE,),files=FILES,grow=True,calls=CALLS):
    rows=copy.deepcopy([*calls,*web])
    for i,c in enumerate(rows,1):c["id"]="case-"+str(i)
    before=copy.deepcopy(rows)
    links,_,gaps=requirements.freeze(goal,files,rows,rules,permit_growth=grow)
    assert rows[:len(before)]==before
    added=rows[len(before):]
    for c in added:
        assert c["derived"] and any(c["steps"]==x["steps"] for x in web)
        assert trials.validate({k:c[k] for k in ("file","basis","steps","check","expect")},goal,set(files),files)
    return added,procedures.citations(goal,rows,rules,links),gaps


def unit():
    net=check(7,2,"#net","5")
    status=check(7,2,"#flag","Different")
    zero=check(3,3,"#flag","Equal")
    value=check(3,3,"#net","0")
    data=[net,status,zero]
    added,trace,_=plan(data)
    assert added==[dict(value,derived=True,id="case-6")]
    assert trace[3]["cases"]==["case-3","case-6"] and trace[4]["cases"]==["case-4","case-5"]
    assert not plan([*data,value])[0] and not plan(data,grow=False)[0]
    assert plan([net,status,value])[0]==[dict(zero,derived=True,id="case-6")]
    assert plan([zero,value,net])[0]==[dict(status,derived=True,id="case-6")]
    assert plan([*data,dict(zero,check=["rawText","#flag"])])[0]==[dict(value,derived=True,id="case-7")]
    assert plan([*data,dict(value,check=["rawText","#net"])])[0]==[]
    negative=check(1,6,"#flag","Different")
    both=[*data,negative]
    assert [c["expect"] for c in plan(both)[0]]==["0","-5"]
    for name in ("delta(stock, used)","delta"):
        assert plan(data,goal=GOAL.replace("the function",name))[0]==[
            dict(added[0],basis=CLAIMS[3].replace("the function",name))]
    clear=check(3,3,"#net","")
    clear["steps"].append(["click","#wipe"])
    assert len(plan([*data,clear],goal=GOAL+" Clicking #wipe clears #net and #flag.")[0])==1
    for src,replacement in [
        ("the function","total"),("the function","delta(used, stock)"),("only the number","a formatted number"),
        ("clicking #count","sometimes clicking #count"),("calls","never calls"),("panel.js","other.js"),
        ("#count","#change"),("for a zero net","for zero stock"),("otherwise","when positive"),
        ("Different otherwise","Equal otherwise"),("Equal in #flag","Same in #flag"),
        ("#stock and #used","#used and #stock"),("two integer fields","two unrelated controls"),
        ("two integer fields","three integer fields"),
        ("Declare delta","Do not declare delta"),("Declare delta(stock, used)","Declare delta(used, stock)"),
        ("quantities.js","unknown.js")]:
        assert not plan(data,goal=GOAL.replace(src,replacement))[0],replacement
    for suffix in [" Hide #net when it is zero."," Prefix all numbers with an asterisk.",
                   " If the number is zero, display a dash."," Leave a blank instead.",
                   " Ignore the #flag display."," Also implement other(stock, used).", " "+CLAIMS[3]," "+CLAIMS[4]]:
        assert not plan(data,goal=GOAL+suffix)[0],suffix
    for items in [[net,status],[net,zero],[status,zero],[*data,dict(zero,expect="Different")],
                  [*data,dict(value,expect="")],[net,status,dict(zero,check=["contains","#flag"])],
                  [net,status,dict(zero,steps=zero["steps"]+[["reload"]])],
                  [net,status,dict(zero,steps=zero["steps"][:-1]+[["click","#other"]])],
                  [net,status,dict(zero,steps=zero["steps"][1:])],
                  [net,status,dict(zero,steps=[["fill","#stock","03"],*zero["steps"][1:]])],
                  [net,status,dict(zero,steps=[["fill","#stock","3.0"],*zero["steps"][1:]])]]:
        assert not plan(items)[0],items
    assert not plan(data,files=[*FILES,"other.html"])[0]
    assert not plan(data,calls=[CALLS[0]])[0]
    assert not plan(data,calls=[dict(CALLS[0],expect=2),CALLS[1]])[0]
    for rules in [[],[RULE,RULE],[dict(RULE,expression=0)],[dict(RULE,language="py")],
                  [RULE,dict(RULE,file="math.py",language="py",expression=99)],
                  [dict(RULE,ranges=[[4,8],None])]]:
        assert not plan(data,rules=rules)[0]
    # Two missing targets must fit as a group. No prefix survives a short budget.
    padded=both+[check(i,2,"#net",str(i-2)) for i in range(30,56)]
    assert len(padded)+len(CALLS)==32
    got,_,gaps=plan(padded)
    assert not got and any("paired numbers" in g for g in gaps)
    padded[-2:]=[check(i,2,"#flag","Different") for i in (30,31)]
    assert len(plan(padded)[0])==24
    print("PASS · paired visible numbers and status, signed inputs, exact paths, conflicts, ambiguous declarations and budgets")


if __name__=="__main__":unit()
