"""Check whole-number agreement beyond binary64's consecutive integers."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as NS
import json,sys,os,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frostbolt import requirements, contracts, trials, verification
from frostbolt.kit import prepare
from frostbolt.store import Store
from frostbolt.proof_tools import Unavailable
FILES=["amount.py","lib/amount.js"]
PAIR="In lib/amount.js and amount.py implement the same function total(base, fee) with identical integer results."
SCOPE="In amount.py all inputs are integers."
CALC="Return the base plus the fee."
GOAL=" ".join((PAIR,SCOPE,CALC))
PROPS=[dict(file=file,call="total",basis=CALC,parameters=["base","fee"],rule="base+fee") for file in FILES]
ROWS=[dict(kind=lang,call="total",id=f"case-{i*2+j}",file=FILES[i],args=[x,y],expect=x+y,basis=CALC)
      for i,lang in enumerate(("py","js")) for j,(x,y) in enumerate(((5,7),(-3,4)),1)]
def planned(goal=GOAL,props=None,rows=None,allow=True):
    proposal=dict(properties=deepcopy(PROPS if props is None else props))
    rows=deepcopy(ROWS if rows is None else rows)
    before=deepcopy((rows,proposal))
    rules,_=trials.designer_rules(dict(files=FILES),FILES,goal,rows,proposal,share=allow)
    assert (rows,proposal)==before
    return rules
def rejects(fn,*args):
    try:fn(*args)
    except (TypeError,KeyError,ValueError,Unavailable):return
    assert False,fn
def test_plan():
    rules=planned()
    from frostbolt import project,roles
    suite=dict(cases=deepcopy(ROWS),obligations=rules)
    before=deepcopy(suite)
    terms=project.integer_terms(GOAL,suite,FILES)
    assert "Required integer precision" in terms and "BigInt" in terms and "display" not in terms
    assert "arithmetic" in roles.task("research","job",FILES) and "BigInt" not in roles.task("research","job",FILES[:1])
    assert project.integer_terms(GOAL,suite,FILES,True)==terms
    assert not project.integer_terms(GOAL,suite,FILES[:1])
    assert not project.integer_terms(GOAL+" Use small integers.",suite,FILES)
    assert not project.integer_terms(GOAL.replace(SCOPE,""),suite,FILES)
    assert not project.integer_terms(GOAL,dict(suite,obligations=rules[:1]),FILES)
    fake=deepcopy(suite)
    fake["obligations"][1]["precision_examples"][0]["exact"]="3"
    rejects(project.integer_terms,GOAL,fake,FILES)
    assert suite==before
    top=contracts.JS_SAFE
    py,js=rules
    for pair in (rules,planned(props=PROPS[:1]),planned(props=[PROPS[1]])):
        assert len(pair)==2 and pair[0]["precision_examples"]==pair[1]["precision_examples"]
        assert 1<=len(pair[0]["precision_examples"])<=3
        for r in pair:
            assert contracts.precision_inputs(r)[0]==[top,2]
            for p in r["precision_examples"]:
                args=p["args"];value=int(p["exact"])
                assert all(abs(x)<=top for x in args) and value==sum(args) and value!=int(float(value))
                assert not contracts.applies(r,args) and contracts.measured_input(r,args)
            assert not contracts.measured_input(r,[top+1,1])
            assert not contracts.measured_input(r,[float(top),2])
    for s in ("Within the safe range.", "Restrict inputs to small integers.", "All arguments are between -30 and 30.",
              "Return approximately the same number.", "At most 20 per job.", "The second function can differ.",
              "Use 32-bit integers.", "No overflow allowed.", "For positive inputs only.", "Limit the amount to 8.",
              PAIR, SCOPE):
        assert all("precision_examples" not in r for r in planned(GOAL+" "+s)),s
    for restricted in [planned(GOAL.replace(SCOPE,"")),planned(allow=False),planned(GOAL.replace('identical','similar')),
                       planned(props=[dict(r,ranges=[[-8,8],None]) for r in PROPS]),planned(rows=ROWS[:-1]),
                       planned(rows=[*ROWS[:-1],dict(ROWS[-1],expect=2)])]:
        assert all("precision_examples" not in r for r in restricted)
    for expr in (["min",["max",0,"x0"],1000],["*",2,"x0"],"x0",1):
        # Even integer results from doubling a safe integer remain representable.
        assert contracts.precision_examples(dict(js,expression=expr))==[]
    assert contracts.precision_examples(dict(js,expression=["-","x0","x1"]))
    assert not contracts.precision_examples(dict(js,ranges=[[0,10],None]))
    for field,raw in (("args",[top,3]),("args",[float(top),2]),("exact","9007199254740992")):
        altered=deepcopy(js)
        altered["precision_examples"][0][field]=raw
        rejects(contracts.precision_inputs,altered)
    altered=deepcopy(js)
    altered["precision_examples"].pop()
    rejects(contracts.precision_inputs,altered)
    positive=[dict(r,args=[3,4],expect=7) if r["args"][0]<0 else dict(r) for r in ROWS]
    for extra in ("Inputs are 0 to 99.", "Valid inputs are [-8, 8].", "Neither argument may exceed 500.",
                  "Each input is 0–100.", "Use int32.", "The base and fee are 0 through 100.",
                  "Base must never be negative.", "Only fee can be negative.", "base >= 0.",
                  "Both are unsigned integers.", "Inputs must be between zero and nine."):
        restricted=GOAL+" "+extra
        proposed,issues=trials.designer_rules(dict(files=FILES),FILES,restricted,positive,dict(properties=PROPS),share=True)
        assert not proposed and any("limits some inputs" in m for m in issues),(extra,proposed,issues)
        cases=deepcopy(positive)
        links,notes,gaps=requirements.freeze(restricted,FILES,cases,rules)
        assert cases==positive and not any(c.get("precision_examples") for c in proposed),extra
    bounded=planned(GOAL+" Inputs are 0 to 99.",rows=positive,props=[dict(p,ranges=[[0,99],[0,99]]) for p in PROPS])
    assert len(bounded)==2 and not any(r.get("precision_examples") for r in bounded)
    scoped=planned(GOAL+" Base cannot be negative.",rows=positive,props=[dict(p,ranges=[[0,99],None]) for p in PROPS])
    assert len(scoped)==2 and all(r["ranges"]==[[0,99],None] for r in scoped)
    assert not contracts.constrained_inputs("Treat negative inputs as zero. In data.json store [2,3].",["base","fee"])
    print("PASS · numeric intervals, named limits, bit widths and signs prevent out-of-domain comparisons")
    assert not contracts.constrained_inputs("Try inputs 0 and 3. If base is negative, treat it as zero.",["base","fee"])
    params=["units","zones","discount"]
    for branch in ("Nonpositive units ship for 0.","Non-negative zones cost 15 cents.",
                   "Nonpositive inputs return zero.", "Nonpositive discount is treated as 0."):
        assert not contracts.constrained_inputs(branch,params),branch
        assert contracts.constrained_inputs(branch+" Only nonnegative units are valid.",params)=={0}
    assert contracts.constrained_inputs("Units are limited to 100.",params)=={0}
    assert contracts.constrained_inputs("Nonpositive units only.",params)=={0}
    assert contracts.constrained_inputs("Nonnegative inputs are accepted.",params)=={0,1,2}
    assert contracts.constrained_inputs("Nonpositive units ship for 0 but zones must be nonnegative.",params)>={1}
    print("PASS · signed branches keep the declared integer domain and separate restrictions still apply")
    assert not contracts.integer(top)
    rejects(contracts.validate,dict(PROPS[0],precision_examples=py["precision_examples"]),GOAL,ROWS)
    print("PASS · exact model boundary, safe inputs, explicit scope, unchanged proposal bounds and forged records refused")
    return rules
def test_cells(rules):
    with tempfile.TemporaryDirectory(prefix="fb-integer-") as name:
        home=Path(name).resolve()
        os.environ["HOME"]=str(home)
        h=home/".hermes";h.mkdir()
        db=Store(h)
        prepare(db.root)
        def exercise(js,py=None,view=None):
            src={FILES[0]:py or "def total(base,fee): return base + fee",FILES[1]:js}
            context=NS(core=NS(data=db.root),view=view or {},s=dict(review=str(home),suite=dict(sha256=trials.digest(rules))))
            return verification.measure(context,dict(obligations=rules),src,trials.adapter_python(),trials.canonical)
        rounded="function total(base,fee){return base+fee}"
        exact=("function total(base,fee){const n=BigInt(base)+BigInt(fee);"
               "return n>9007199254740991n||n< -9007199254740991n?n:Number(n)}")
        first=exercise(rounded)
        assert [r["status"] for r in first[0]["results"]]==["TESTED","VERIFIED","VERIFIED"],first[0]["results"]
        observed=first[1]["results"][0]
        assert observed["status"]=="VIOLATION" and observed["failed"]==3,observed
        assert observed["witness"]["expected"]==contracts.JS_SAFE+2 and observed["witness"]["observed"]["value"]==contracts.JS_SAFE+1
        assert "9007199254740993" in observed["reason"]
        before=dict(verification=first,round=1,suite=trials.digest(rules))
        view=dict(round=1,trialDrafts=[{"examples":before}])
        after=exercise(exact,view=view)
        assert after[1]["regressions"]==[observed["witness"]["args"]]
        assert verification.preserved(before,dict(verification=after))
        for item in after:
            assert len({x["id"] for x in item["replays"]})==2 and len({x["sha256"] for x in item["replays"]})==1
            measured=item["results"][0]
            assert measured["status"]=="TESTED" and measured["control"]
            assert all(json.loads(q["observed"])["value"]==int(q["exact"]) for q in measured["precision"])
        for name in ("observed","exact","args"):
            suspect=deepcopy(after[1])
            suspect["results"][0]["precision"][0][name]="missing"
            rejects(verification.validate,rules[1],suspect,exact)
        suspect=deepcopy(after[1]);suspect["results"][0].pop("precision")
        rejects(verification.validate,rules[1],suspect,exact)
        for change in ("only precision","missing rule","incorrect fingerprint","duplicate"):
            suspect=deepcopy(after[1])
            result=suspect["results"][0]
            if change=="only precision":result["inputs"]=[p["args"] for p in result["precision"]]
            if change=="missing rule":result["inputs"].remove(rules[1]["rule_examples"][0]["args"])
            if change=="duplicate":result["inputs"].append(result["inputs"][0])
            result["count"]=len(result["inputs"])
            result["inputs_sha256"]=trials.digest(result["inputs"]) if change!="incorrect fingerprint" else "a"*64
            rejects(verification.validate,rules[1],suspect,exact)
        suspect=deepcopy(first[1]);suspect["results"][0]["witness"]["observed"]["value"]=99
        rejects(verification.validate,rules[1],suspect,rounded)
        print("PASS · exact integers, real rounded one-unit discrepancy, two calibrated reads, replay through repair and incomplete receipts refused")
if __name__=="__main__":
    rules=test_plan()
    if "--plan" not in sys.argv:test_cells(rules)
