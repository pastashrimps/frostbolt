"""Automatic discovery and two real registrations, only inside an upstream disposable demo."""
import json, os, sys, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Fixture,Flow,Store
from frostbolt.kit import prepare

def add_level(root, ice, fixtures, mode="alternative"):
    from engine.registry import inspect, pin, profile, write
    kit = ice.parents[1]
    trial=fixtures.KIT/"scratch/csv"
    # Only these two specific disposable fixtures. Never enroll a user checkout.
    assert mode in ("alternative","changed")
    assert root==trial/"app" and kit==trial/"local" and ice==kit/"bin/iceblock"
    assert root.resolve()==root and kit.resolve()==kit and trial.is_relative_to(Path.home())
    cfg=fixtures.CATALOG["brightness"]
    feature=cfg["feature"]
    entry,tests,rulefile="level.py","TESTS-level.py","RULE-level.md"
    _,code=fixtures.script(cfg,mode)
    for name,text in ((entry,code),(tests,fixtures.tests(cfg,entry,mode)),(rulefile,cfg["text"]+"\n")):
        with (root/name).open("x") as f:
            f.write(text)
    folder=profile(root,feature,kit,create=True)
    (folder/"assets").mkdir()
    adapter,program=fixtures.adapter(cfg,entry,mode)
    (folder/"assets"/adapter).write_text(program)
    domain=cfg["domain"]
    write(folder/"claim.json",dict(format="riptide-claim/1",feature=feature,version=1,
        behavior=cfg["category"]+" at the JSON interface",standards=[],
        requirement=dict(id=cfg["rule"],text=cfg["text"],authority="Frozen fixture only",references=[rulefile]),
        domain=dict(input=domain[0],output=domain[1],limits=domain[2]),
        examples=[dict(id=f"p{i}",input=x,expected=y) for i,(x,y) in enumerate(cfg["examples"])],
        faults=cfg["faults"],sources=[entry],exclusions=["Out-of-domain input","Large workloads"]))
    write(folder/"driver.json",dict(kind=cfg["language"],entry="assets/"+adapter,timeout=12,support=[],
        specimens=dict(good="reference",faulty="negative",subject="project"),policy="tracked"))
    (folder/"guide.md").write_text("Exercise the shipped synthetic brightness rule with JSON values.")
    stamp=inspect(root,feature,kit)
    pin(root,feature,stamp["fingerprint"],"Isolated upstream test fixture only",kit)
    args=[str(root),"--feature",feature]
    doc,_=fixtures.execute(ice,"draft",*args)
    dest=Path(doc["path"])
    assert dest.is_relative_to(kit/"procedures") and dest.resolve()==dest
    write(dest,dict(version=1,runner="python",entry=tests,args=[],format="unittest",
            min_passed=2,max_skipped=0,timeout=15,env={},protected=[]),replace=True)
    label,_=fixtures.execute(ice,"inspect",*args)
    fixtures.execute(ice,"pin",*args,"--fingerprint",label["fingerprint"],"--reviewer","Frozen synthetic brightness only")
    return feature

def main():
    home=Path.home()/".hermes"
    home.mkdir()
    db=Store(home)
    template=prepare(db.root)
    sys.path.insert(0,str(template/"frostbolt/lib"))
    from demo import stage
    demo=Path.home()/"Documents"/"Practice"
    demo.mkdir(parents=True)
    root,runner,ice,args,fixtures=stage(demo)
    add_level(root,ice,fixtures)
    source=root/"calculate.py"
    faulty=source.read_text()
    _,fixed=fixtures.script(fixtures.CATALOG["columns"],"alternative")
    source.write_text("print('[]')\n")
    class Practice(Flow):
        def connect(self):
            super().connect()
            self.core.kit=runner.parents[2]
    f=Fixture()
    f.answers.update(research=dict(plan="Parse CSV and preserve quoted commas. Check all five cases.",markers=["run"],targets=["calculate.py"]),
        design=dict(review="Check the case with commas.",counterexample="Splitting at all commas loses quoting.",blocking=False),
        build=dict(files={"calculate.py":faulty}),repair=dict(files={"calculate.py":fixed}))
    def call(msg,phase,session="auto"):
        flow=Practice(home,session,f)
        result=flow.command(msg)
        v,s=db.load(session)
        assert v and v["phase"]==phase and not v["attention"],(v and v.get("attention"),result[:900])
        print(phase,v["choices"],[r["id"] for r in v["features"]],flush=True)
        return v
    msg=Practice(home,"protected",f).command("start Update the test files.\nWorkspace: "+str(root)+"\nFiles: TESTS-level.py, RULE-level.md")
    assert "protected" in msg and not db.load("protected")[0],msg
    v=call("start Improve CSV.\nWorkspace: "+str(root)+"\nFeature: record","approval","explicit")
    assert "TESTS-level.py" in v["protected"] and "RULE-level.md" in v["protected"]
    assert len(v["features"])==1 and v["features"][0]["id"]=="record"
    call("stop "+v["code"],"closed","explicit")
    # Whole checkout, without Feature or Files. Registered tests and rules are read-only.
    v=call("start Fix quoting, check for regressions.\nWorkspace: "+str(root),"approval")
    assert v["whole"] and v["iceAuto"] and len(v["features"])==2
    assert "TESTS-level.py" in v["protected"] and "RULE-level.md" in v["protected"] and "level.py" in v["editable"]
    v=call("approve "+v["code"],"decision")
    assert v["result"]["outcome"]=="VIOLATION" and "repair" in v["choices"]
    assert len(v["proof"][0]["features"])==2
    reports=v["reports"][-1]["features"]
    assert {item["feature"]:item["outcome"] for item in reports}=={"level":"TESTED","record":"VIOLATION"}
    assert len({x["run"] for x in reports+v["proof"][0]["features"]})==4
    assert v["result"]["claims"][v["repairClaim"]]["iceblock"]["feature"]=="record"
    assert db.load("auto")[1]["runtimeBaseline"]
    v=call("repair "+v["code"]+" "+v["witness"],"decision")
    assert "repair" not in v["choices"]
    second=v["reports"][-1]["features"]
    assert len({x["run"] for x in second+reports})==4 and all(x["outcome"]=="TESTED" for x in second)
    assert v["result"]["outcome"]=="UNTESTED" and "accept-gaps" in v["choices"]
    assert source.read_text()==fixed
    v=call("stop "+v["code"],"closed")
    # Explicit per-project permission may spend the same single correction on a
    # named, verified native witness when the draft did not already use it.
    source.write_text("print('[]')\n")
    v=call("start Fix CSV quoting.\nWorkspace: "+str(root)+"\nRepairs: auto","approval","delegated")
    assert v["repairs"]=="auto" and not v["autopilot"] and not v["proof"]
    v=call("approve "+v["code"],"decision","delegated")
    assert [w["role"] for w in v["workers"]][-3:]==["review","repair","review"]
    assert len(v["reports"])==2 and v["reports"][0]["outcome"]["outcome"]=="VIOLATION"
    assert db.load("delegated")[1]["correctionUsed"] and source.read_text()==fixed
    assert all(x["outcome"]=="TESTED" for x in v["reports"][-1]["features"])
    assert "repair" not in v["choices"] and not v.get("exported")
    call("stop "+v["code"],"closed","delegated")
    print("PASS · explicit in-place permission consumed one genuine native witness and returned to independent QA")
    v=call("qa Check just the level file.\nWorkspace: "+str(root)+"\nFiles: level.py","decision","slice")
    assert len(v["reports"][0]["features"])==1 and v["reports"][0]["features"][0]["feature"]=="level"
    assert v["result"]["overall"]=="open"
    call("stop "+v["code"],"closed","slice")
    bound,_=fixtures.execute(ice,"scope",str(root),"--feature","record","--json")
    scope="\nWorkspace: "+str(root)+"\nFiles: calculate.py\nFeature: record"
    different=bound["behavior"].swapcase()
    assert different!=bound["behavior"]
    v=call("start "+different+scope,"approval","case_initial")
    assert v["feature"] is None and v["features"][0]["claim"]!="public-output"
    assert "binding" not in db.load("case_initial")[1]
    call("stop "+v["code"],"closed","case_initial")
    v=call("start "+bound["behavior"]+scope,"approval","case_revise")
    assert v["feature"]=="record"
    v=call("revise "+v["code"]+" "+different,"approval","case_revise")
    assert v["feature"] is None and v["features"][0]["claim"]!="public-output"
    assert "binding" not in db.load("case_revise")[1]
    call("stop "+v["code"],"closed","case_revise")
    print("PASS · case-only requirement changes stay separate from approved feature claims")
    v=call("start "+bound["behavior"]+"\nWorkspace: "+str(root)+"\nFiles: calculate.py","approval","revision")
    assert v["feature"]=="record"
    v=call("revise "+v["code"]+" Also support tab separated values.","approval","revision")
    assert v["feature"] is None and "binding" not in db.load("revision")[1] and v["features"][0]["claim"]!="public-output"
    assert v["featureScope"]==v["features"][0]
    call("stop "+v["code"],"closed","revision")
    source.write_text(faulty)
    import shutil
    shutil.copytree(template/"skills/diagnosing-bugs",runner.parents[2]/"skills/diagnosing-bugs")
    v=call("diagnose Find the CSV quoting issue.\nWorkspace: "+str(root)+"\nFiles: calculate.py","findings","direct")
    flow=next(p for p in reversed(f.packets) if p["role"]=="diagnose")
    assert v["proof"][-1]["features"][0]["outcome"]=="VIOLATION"
    assert flow["results"]["outcome"]=="TESTED" and (flow.get("independent_feature_check",[{}])[0].get("outcome")=="VIOLATION"
            or "independent_feature_check" in flow["details_available"]),list(flow)
    call("stop "+v["code"],"closed","direct")
    source.write_text(fixed)
    pid=next((ice.parents[1]/"procedures").iterdir())
    (pid/"level").rename(demo/"saved-level-procedure")
    v=call("qa Inspect the finite brightness examples.\nWorkspace: "+str(root)+"\nFiles: level.py","decision","examples")
    current=v["reports"][-1]["features"][0]
    assert current["outcome"]=="UNTESTED" and current["finite"]["outcome"]=="TESTED",current
    assert "accept-gaps" in v["choices"]
    v=call("accept-gaps "+v["code"],"closed","examples")
    print("PASS · separately approved examples replay automatically without credit for missing native tests")
    print("PASS · auto-discovery across two independent verified procedures, baseline, control exclusion, repair, fresh receipts and honest scope gaps")
if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-automatic-") as d:
        os.environ["HOME"]=str(Path(d).resolve())
        main()
