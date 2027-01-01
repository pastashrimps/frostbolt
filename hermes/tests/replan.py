"""Only a prebuild testing objection may trigger one fresh, independently reviewed procedure."""
from pathlib import Path
import os, sys, tempfile
sys.path.insert(0, str(Path(__file__).resolve().parent))
from procedures import Reader
from generated import GOAL, RIGHT, CASES
from exercise import Flow, Store
from frostbolt import assist
from frostbolt.store import Refused
import copy


class Planner(Reader):
    def __init__(self, reason, second):
        super().__init__()
        self.reason=reason
        self.second=second
        self.answers.update(build=RIGHT, tests=dict(tests=CASES,limits=[]))

    def run(self,flow,assignment,worker):
        if worker["role"]=="tests":
            offered=flow.data.get("extendable")
            if flow.view["round"]==1:
                assert not offered and not flow.data.get("frozen_examples")
                if self.second=="extend":
                    self.answers["tests"]=dict(tests=CASES,properties=[dict(file="main.py",call="clamp_score",
                        basis="range 0–100",parameters=["score"],rule="max(0,min(100,score))")])
            else:
                assert offered,flow.data.keys()
                base=flow.data["frozen_examples"]
                assert base["tests"]==CASES and "results" not in flow.data
                if self.second in ("extend","conflict"):
                    extra=dict(CASES[0],args=[67],expect=67,basis="Preserve in-range values")
                    if self.second=="conflict":extra=dict(CASES[0],expect=10)
                    self.answers["tests"]=dict(extend_prior=True,tests=[extra],limits=["Integer examples."])
        if worker["role"]=="design":
            objection=flow.view["round"]==1 or self.second=="still-blocked"
            row=dict(review="The plan must exercise the lower and upper bounds." if objection else "Both bounds and the interior are covered.",
                counterexample="A cap alone lets negative scores through.",blocking=objection,revision_kind=self.reason)
            if not objection and self.second in ("resolved","extend"):
                row["resolved_prior"]=True
            self.answers["design"]=row
        return super().run(flow,assignment,worker)


def test():
    h=Path.home()/".hermes"
    h.mkdir()
    db=Store(h)
    for key,cmd,reason,second,rounds in [
        ("clear","autopilot python ","tests","resolved",2),
        ("extended","autopilot python ","tests","extend",2),
        ("unclear","autopilot python ","tests","missing",2),
        ("again","autopilot python ","tests","still-blocked",2),
        ("scope","autopilot python ","scope","resolved",1),
        ("owner","start python ","tests","resolved",1),
    ]:
        msg=Flow(h,key,Planner(reason,second)).command(cmd+GOAL)
        v,s=db.load(key)
        assert v and len(v["plans"])==v["round"]==rounds, (key,msg[:1000],v and v.get("attention"))
        assert v["plans"][0]["blocked"] and all(p["goal"]==GOAL for p in v["plans"])
        assert not any(w["role"]=="build" and w["round"]==1 for w in v["workers"])
        assert sum(w["role"]=="design" for w in v["workers"])==rounds
        if rounds==2:
            assert s["reviewFeedback"]["review"]==v["plans"][0]["challenge"]
            assert v["plans"][0]["procedure"]["generated"]!=v["plans"][1]["procedure"]["generated"]
        if key=="extended":
            old,new=[x["testSuite"] for x in v["plans"]]
            assert new["cases"][:len(CASES)]==old["cases"][:len(CASES)]
            assert any(c.get("args")==[67] and c["expect"]==67 for c in new["cases"])
            assert new["obligations"][0]["expression"]==old["obligations"][0]["expression"]
            assert len(new["obligations"][0]["links"])==5
            assert not assist.prior_examples(v,s,v["files"])  # post-build results are never an input
        if key in ("clear","extended"):
            assert v["delegated"]==["revise","approve"] and not v["plans"][-1]["blocked"],msg[:1100]
            assert v["result"]["outcome"]=="TESTED" and sum(w["role"]=="build" for w in v["workers"])==1
        else:
            assert v["phase"]=="objection" and v["plans"][-1]["blocked"] and not v["autopilot"],msg[:900]
            assert v["delegated"]==(["revise"] if rounds==2 else [])
            assert not any(w["role"]=="build" for w in v["workers"])
    print("PASS independent second design, bounded retry, explicit resolution, owner and scope gates")
    msg=Flow(h,"conflict",Planner("tests","conflict")).command("autopilot python "+GOAL)
    v,s=db.load("conflict")
    assert v["phase"]=="hold" and "conflicted" in v["attention"],(msg[:300],v.get("attention"))
    assert not v["reports"] and not any(w["role"]=="build" for w in v["workers"])
    for key,value in (("goal","Different task."),("id","other-project"),("inplace",True),("round",3),("reports",[{}])):
        check=dict(v,autopilot=True)
        check[key]=value
        try:assert assist.prior_examples(check,s,v["files"]) is None
        except Refused:pass
    assert not assist.prior_examples(dict(v,autopilot=True),s,["other.py"])
    base=assist.prior_examples(dict(v,autopilot=True),s,v["files"])
    assert base and base["tests"]==CASES
    for proposal in [dict(tests=[]),dict(tests=[CASES[1]]),dict(tests=[dict(CASES[0],file="outside.py")]),
                     dict(tests=[dict(CASES[0],args=[51],expect=51)],properties=[])]:
        try:assist.extend_examples(v,s,v["files"],base,proposal)
        except Refused:pass
        else:raise AssertionError(proposal)
    changed=copy.deepcopy(dict(v,autopilot=True))
    changed["plans"][0]["testSuite"]["cases"][0]["expect"]=100
    try:assist.prior_examples(changed,s,v["files"])
    except Refused:pass
    else:raise AssertionError("A modified earlier proposal was accepted.")
    print("PASS same-project additions retain tests and properties. Conflicts, stale data and unsupported additions refused.")


if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-replan-") as d:
        os.environ["HOME"]=str(Path(d).resolve())
        test()
