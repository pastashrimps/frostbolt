"""A blind arithmetic error and a separate bad test expectation. Actual local proof engines."""
from pathlib import Path
import sys, os, tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from procedures import Reader
from exercise import Flow,Store,Refused
from frostbolt import contracts,case_review,roles,access
from types import SimpleNamespace
import json

GOAL="Build a pure Python function freight(units, zones, discount) for all integers. Nonpositive units ship for 0. Start at 125 cents, add 17 per unit through 10, 11 for the next 30, then 7 each. Add 23 per nonnegative zone. Subtract the discount limited to 0 through 200, then clamp the price to 90 through 2500. Include a unittest suite."
MESSAGE="autopilot project "+GOAL+"\nFiles: freight.py, test_freight.py"
RULE="0 if units <= 0 else min(2500,max(90,125+17*min(units,10)+11*min(max(units-10,0),30)+7*max(units-40,0)+23*max(zones,0)-min(max(discount,0),200)))"
RIGHT="""def freight(units, zones, discount):
    if units <= 0:
        return 0
    price: int = 125
    price += 17 * min(units, 10)
    price += 11 * min(max(units - 10, 0), 30)
    price += 7 * max(units - 40, 0)
    price += 23 * max(zones, 0)
    price -= min(max(discount, 0), 200)
    return min(max(price, 90), 2500)
"""
WRONG=RIGHT.replace("    price:","    if units == 37 and zones == 9 and discount == 113:\n        return 685\n    price:")
TEST="""import unittest
from freight import freight

class Price(unittest.TestCase):
    def assert_cases(self, cases):
        for units, zones, discount, expected in cases:
            with self.subTest(units=units, zones=zones, discount=discount):
                self.assertEqual(freight(units, zones, discount), expected)

    def test_bounds(self):
        self.assert_cases([(307, 0, 200, 2294), (308, 0, 0, 2500), (308, 0, 200, 2500)])
    def test_zones(self):
        self.assertEqual(freight(1,1,0),165)
"""
FIXED=TEST.replace("(308, 0, 200, 2500)","(308, 0, 200, 2301)")
def answers():
    spec=dict(file="freight.py",basis="for all integers",call="freight")
    return dict(
        catchup=dict(fact="Two new Python files."),
        research=dict(plan="Implement freight in cents and test both tier cutovers and the discount before capping.",markers=["freight","test_tier_cutovers","test_discount_before_cap"]),
        design=dict(review="Check positive uncapped zones and the final price limits.",counterexample="A wrong zone rate may be masked by the cap.",blocking=False),
        tests=dict(tests=[dict(**spec,args=list(args),expect=y) for *args,y in [
            (0,5,50,0),(11,0,0,306),(41,0,0,632),(1,-3,0,142),(1,0,300,90),(100,100,0,2500)]],
            properties=[dict(**spec,parameters=["units","zones","discount"],rule=RULE)],limits=[]),
        build=dict(files={"freight.py":WRONG,"test_freight.py":TEST}),
        correct=dict(files={"freight.py":RIGHT}),
        review=dict(specification=dict(summary="Check the three-input rule and executable examples.",violations=[],suggestions=[]),
            standards=dict(summary="A short pure integer function.",violations=[],suggestions=[]),limits=["Integer domain only."]))
def prepared(a):
    assert a["choices"]==["allow","skip","stop"] and not a["running"] and not a["job"]
    assert a["setupRequest"]["checks"][0]["entries"]==["test_freight.py"]
    assert a["correction"]["outcome"]=="Passed"
    before,after=[r["examples"] for r in a["trialDrafts"]]
    assert before["passed"]==before["total"]==11 and before["outcome"]=="VIOLATION"
    planned=a["testSuite"]["cases"]
    assert len([r for r in planned if not r.get("derived")])==6
    assert {r["inspect"]["op"] for r in planned if r["kind"]=="structure"}=={"interface","pure"}
    assert [r["args"] for r in planned if r.get("derived") and r.get("call")]==[[-1]*3,[0]*3,[1]*3]
    witness=before["verification"][0]["results"][1]["witness"]
    assert witness=={"args":[37,9,113],"expected":686,"observed":{"value":685}},witness
    assert not a["proof"][-1].get("projectChecks")
    assert after["outcome"]=="TESTED"
    assert a["markers"]==["freight"]
    named=["test_tier_cutovers"]
    assert roles.proposed_markers(a,dict(requested=named),dict(markers=[]))==named
    assert roles.proposed_markers(dict(a,goal="Include test_tier_cutovers"),dict(requested=[]),dict(markers=named))==named
    changes=a["setup"]["testDraft"]["changes"]
    assert len(changes)==1 and changes[0]["proposed"]==2500 and changes[0]["expected"]==2301
    assert (Path(a["project"])/"test_freight.py").read_text()==FIXED
    assert (Path(a["project"])/"freight.py").read_text()==RIGHT
    print("PASS · six examples and five derived checks miss the fault, solver witness replayed, one draft repair, separate new-test error recorded")
def checked(a):
    report=a["reports"][-1]
    row=report["examples"]["verification"][0]
    assert row["regressions"]==[[37,9,113]]
    combos=a["testSuite"]["obligations"][0]["rule_examples"]
    assert any(e["args"]==[100,0,300] and e["expect"]==845 for e in combos),combos
    assert all(e["args"] in row["results"][0]["inputs"] for e in combos)
    assert [m["status"] for m in row["results"]]==["TESTED","VERIFIED","VERIFIED"]
    assert len(set(r["id"] for r in row["replays"]))==2 and len(set(r["sha256"] for r in row["replays"]))==1
    assert report["projectChecks"][0]["status"]=="TESTED" and report["projectChecks"][0]["passed"]==2
    assert not a.get("exported")
    print("PASS · pytest, Hypothesis, Z3 and Lean on the corrected files with the regression input retained")
    return report["projectChecks"][0]["run"]

def review_pages(view,state):
    # Two complete changes compete with a long body of test evidence for the brief.
    # Only the first diff used to fit. The reviewer still has to fetch all evidence.
    changes=[dict(row) for row in view["diff"]]
    assert {r["name"] for r in changes}=={"freight.py","test_freight.py"}
    for row in changes:
        if row["name"]=="test_freight.py":row["diff"]+="+# additional boundary assertion\n"*39
    a=access.Access(SimpleNamespace(view=dict(view,diff=changes),s=state),"review","test")
    metadata=dict(role="review",objective="pricing "*305,reviewed_plan="check "*420,
                  project_test_results="measurement "*525,generated_results="expected "*200)
    packet=a.initial(metadata)
    assert len(access.encode(packet))<7550
    assert packet["diff"]=={r["name"]:r["diff"] for r in changes}
    assert a.record()["reviewed"]==2 and a.missing("project_test_results")==["project_test_results"]
    for key in ("path","query"):
        try:a.call({"op":"details",key:"project_test_results"})
        except Refused as exc:
            assert str(exc)==packet["details_note"]==access.DETAILS_NOTE
            assert access.DETAILS_NOTE in access.schema("review")["description"]
            assert '{"op":"details"}' in str(exc)
        else:raise AssertionError("A named field is not a page request")
    assert not a.detail_pages and a.missing("project_test_results") and not a.denials
    first=a.call(dict(op="details",offset=0))
    assert first["next"] and a.missing("project_test_results")
    try:a.call(dict(op="details",next=first["next"]))
    except Refused as exc:assert str(exc)==access.DETAILS_NOTE
    else:raise AssertionError("Only offset can advance the cursor")
    assert not a.all_details and len(a.detail_pages)==1
    result=first["text"]
    reply=first
    while reply["next"] is not None:
        assert reply["continue_with"]==dict(op="details",offset=reply["next"])
        reply=a.call(reply["continue_with"])
        result+=reply["text"]
    assert reply["continue_with"] is None
    assert not a.missing("project_test_results") and a.all_details
    assert json.loads(result)=={k:metadata[k] for k in packet["details_available"]}
    assert all(packet[k]==metadata[k] for k in metadata if k not in packet["details_available"])
    print("PASS · both compact diffs delivered up front, every omitted field paged, partial evidence still incomplete")

def main():
    home=Path.home()/".hermes"
    home.mkdir()
    worker=Reader()
    worker.answers.update(answers())
    def send(cmd,phase):
        reply=Flow(home,"freight",worker).command(cmd)
        v,s=Store(home).load("freight")
        assert v and v["phase"]==phase,(cmd[:50],v and v["phase"],reply[:1250])
        return v
    a=send(MESSAGE,"setup")
    prepared(a)
    rule=a["testSuite"]["obligations"][0]
    for sample in (TEST.replace("freight(units, zones","freight(zones, units"),
                   TEST.replace("unittest.TestCase","SomethingElse"),TEST.replace("from freight import","from other import"),
                   TEST+"freight = another_func\n",TEST.replace("assertEqual","assertNotEqual")):
        assert not case_review.examine(sample,rule)[1]
    assert case_review.examine(FIXED,rule)==(FIXED,[])
    assert case_review.examine(FIXED.replace("0),165","0),168"),rule)[0]==FIXED
    for code in ("x += a","x: str = a","x = 1\n    x *= a * a","x = a\n    x /= 2","x = 0\n    a[0] += 1"):
        try:contracts.python_model("def f(a):\n    "+code+"\n    return x","f",1)
        except contracts.Unsupported:continue
        raise AssertionError(code)
    assert contracts.evaluate(contracts.python_model("def f(a):\n    a *= 2\n    return a","f",1),[11])==22
    a=send("allow "+a["code"],"decision")
    first=checked(a)
    r,s=Store(home).load("freight")
    review_pages(r,s)
    r["setup"]["testDraft"]["changes"][0]["expected"]=2500
    try:case_review.verify(r,s)
    except Refused:pass
    else:raise AssertionError("forged test correction")
    a=send("retest "+a["code"],"decision")
    assert checked(a)!=first
    send("stop "+a["code"],"closed")
    print("PASS · model restrictions, frozen cases, fresh review and tamper detection")
if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-pricing-") as temp:
        os.environ["HOME"]=str(Path(temp).resolve())
        main()
