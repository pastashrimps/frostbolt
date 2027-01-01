"""Check the real solvers, independent child contexts and one-chat QA with synthetic worker replies."""
from pathlib import Path
import sys, tempfile, os, json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from generated import Tester, GOAL, RIGHT, CASES
from exercise import Flow, Store
from frostbolt import contracts, provers, verification, project, workspace

def inspect():
    assert project.parse_start("autopilot lean Prove the integer property.")["files"]==["Proof.lean"]
    assert project.parse_start("autopilot Prove a Lean 4 theorem.")["form"]=="lean"
    for path in ("Proof.lean","law/Formula.lean","lean-toolchain","tools/lean-toolchain"):
        assert workspace.legal(path)==path
    def reject(fn,*args):
        try:fn(*args)
        except (TypeError, ValueError, SyntaxError):return
        raise AssertionError(args)
    for fragment in ["__import__('os')","().__class__","f(x)","x**99","x / 2","x if x else 0","x[0]","y+1","-True", "x*x", "x+0;0"]:
        reject(contracts.parse_rule,fragment,["x"])
    for text in [
        "from prebuilt import score\ndef score(x):return 2*x",
        "def max(x,limit):return 12\ndef score(x):return max(0,x)",
        "def score(x):return x / 2",
        "def score(x):return x if x else 0",
        "def score(x):return x.__dict__",
        "def score(x, y=0):return x",
        "def score(x):return x\ndef score(x):return 0",
        "def score(x):\n if x > 3: x=7\n return x",
        "def score(x):return 1\nscore=2",
    ]:reject(contracts.python_model,text,"score",1)
    for source in ["#eval 1","theorem trueFact : True := by native_decide",
        "axiom injected : False\ntheorem bad : False := injected","import Local",
        "run_cmd test","import Std\nopen Lean","set_option warningAsError false\n",
        "theorem bad : True := by\n  run_tac foo","def x := 3\n",
        "theorem t : let x := 2; x = 2 := by rfl","theorem t (x : Nat := 1) : x = x := by rfl",
        "theorem t : 1 = 1 := by rfl\n#eval IO.println 1"]:
        reject(provers.declarations,source)
    rows=[dict(row,kind="py",id=str(i)) for i,row in enumerate(CASES)]
    base=dict(basis="range 0–100",file="main.py",parameters=["x"],rule="min(100, max(x,0))",call="clamp_score")
    for bad in [dict(base,basis="missing"),dict(base,rule="max(0,x)"),dict(base,ranges=[[0,100]]),
                dict(base,run="unrequested"),dict(base,ranges=[[0,0]]),dict(base,file="../main.py")]:
        reject(contracts.validate,bad,GOAL,rows)
    assert set(contracts.validate(base,GOAL,rows)["methods"])=={"Lean","Hypothesis","Z3"}
    rejected=dict(base,ranges=[[0,100]])
    fallback,issues=contracts.policy(dict(files=["main.py"]),[],GOAL,rows,{"properties":[rejected]})
    assert len(fallback)==1 and fallback[0]["ranges"]==[None] and issues
    assert contracts.policy(dict(files=["main.py"],sourceOnly=True),[],GOAL,rows,{"properties":[base]})==([],[])
    print("PASS · invalid properties, unsafe source, unsupported Lean commands and empty claims excluded")

def main():
    inspect()
    home=Path.home()/".hermes"
    home.mkdir()
    db=Store(home)
    def send(session,worker,text,phase):
        reply=Flow(home,session,worker).command(text)
        v,s=db.load(session)
        assert v and v["phase"]==phase,(phase,reply[:1500])
        return v
    def stop(session,f,v):
        return send(session,f,"stop "+v["code"],"closed")
    f=Tester()
    f.answers["build"]="def clamp_score(score):\n    return 42 if score==73 else max(0,min(score,100))\n"
    pilot=send("blind",f,"autopilot python "+GOAL,"decision")
    before,after=[d["examples"] for d in pilot["trialDrafts"]]
    assert before["passed"]==before["total"]==4 and not before["failed"]
    assert before["outcome"]=="VIOLATION" and "rule-1-z3" in before["verificationFailed"]
    assert pilot["correction"]["outcome"]=="Passed",pilot["correction"]
    assert before["verification"][0]["results"][1]["witness"]["args"]==[73]
    assert "accept" not in pilot["choices"] and not pilot.get("exported")
    assert len(pilot["reports"])==1
    assert "VERIFIED" not in (pilot["result"].get("outcome"),after["outcome"])
    for row in (after,pilot["proof"][-2]["examples"],pilot["proof"][-1]["examples"]):
        proof=row["verification"][0]
        assert row["passed"]==4 and row["outcome"]=="TESTED" and proof["regressions"]==[[73]]
        assert [m["status"] for m in proof["results"]]==["TESTED","VERIFIED","VERIFIED"],proof["results"]
        assert proof["results"][2]["theorems"][0]["statement_sha256"]
        assert [73] in proof["results"][0]["inputs"]
        assert len({x["id"] for x in proof["replays"]})==2 and len({x["sha256"] for x in proof["replays"]})==1
    assert (Path(pilot["project"])/"main.py").read_text()==RIGHT
    output=Flow(home,"blind",f).command("proofs")
    assert all(word in output for word in ("[73]","Lean","Z3","VERIFIED","Axioms","iceblock_equivalence","Latest receipt")),output
    assert any("rule-1-z3"==x["id"] for x in next(p for p in f.packets if p["role"]=="correct")["reproducible_failures"])
    report=Path(pilot["proof"][-1]["examplesRecord"])
    data=json.loads(report.read_text())
    data["verification"][0]["results"][2]["theorems"][0]["statement"]="weakened"
    report.write_text(json.dumps(data))
    assert "receipt changed" in Flow(home,"blind",f).command("accept-gaps "+pilot["code"])
    pilot=send("blind",f,"retest "+pilot["code"],"decision")
    assert pilot["reports"][-1]["examples"]["verification"][0]["regressions"]==[[73]]
    stop("blind",f,pilot)
    print("PASS · four passing cases missed 73, Z3 caught it, repair preserved 73, fresh QA, tamper refusal, retest")
    for i,(candidate,expected) in enumerate([
        ("theorem add_zero_local (x : Nat) : x + 0 = x := by rfl","Passed"),
        ("theorem add_zero_local (x : Nat) : x = x := by rfl","Unresolved")
    ]):
        session="lean"+str(i)
        worker=Tester()
        worker.answers.update(research=dict(plan="Prove add_zero_local for every natural number.",markers=["add_zero_local"]),
            tests=dict(tests=[],limits=[]),
            build="theorem add_zero_local (x : Nat) : x + 0 = x := by sorry",
            correct={"files":{"Proof.lean":candidate}},
            review=dict(specification=dict(summary="Inspect the named declaration and its independent compiler output.",violations=[],suggestions=[]),
                        standards=dict(summary="A standalone theorem.",violations=[],suggestions=[]),limits=[]))
        v=send(session,worker,"autopilot lean Prove add_zero_local for every natural number x. Show x + 0 equals x.","decision")
        assert v["correction"]["outcome"]==expected,(v["correction"],v["trialDrafts"][-1]["examples"])
        last=v["reports"][-1]["examples"]["verification"][0]["results"][0]
        assert last["status"]==("VERIFIED" if i==0 else "VIOLATION"),last
        if not i:assert last["theorems"][0]["axioms"]==[]
        assert ("sorry" in (Path(v["project"])/"Proof.lean").read_text())==bool(i)
        stop(session,worker,v)
    print("PASS · standalone theorem repaired, same name with a weaker statement rejected")
    origin=Path.home()/"Documents/Arithmetic"
    origin.mkdir(parents=True)
    decl="theorem simple : (2 : Nat) + 3 = 5 := by rfl"
    (origin/"Arithmetic.lean").write_text(decl)
    (origin/"lean-toolchain").write_text("leanprover/lean4:v4.0.0")
    (origin/"lakefile.lean").write_text("import Lake")
    for i,mode in enumerate(["auto","source"]):
        job="qa"+str(i)
        v=send(job,worker,"qa Check arithmetic proof\nTesting: "+mode+"\nCopy from: "+str(origin),"decision")
        examples=v["reports"][-1]["examples"]
        if i==0:
            single=examples["verification"][0]["results"]
            assert len(single)==1 and single[0]["status"]=="INCONCLUSIVE" and "lean-toolchain" in single[0]["reason"],single
            assert v["testSuite"]["obligations"][0]["file"]=="Arithmetic.lean"
        else:
            assert not v["testSuite"]["obligations"] and not examples.get("verification")
        assert (origin/"Arithmetic.lean").read_text()==decl
        stop(job,worker,v)
    print("PASS · toolchain mismatch held, Lake build excluded, source-only setting and original preserved")
    (origin/"lean-toolchain").write_text("leanprover/lean4:v4.37.1\n")
    for i in range(6):
        (origin/f"Part{i}.lean").write_text(f"import Std\nnamespace Part{i}\n" + decl + f"\nend Part{i}")
    (origin/"External.lean").write_text("import LocalModule\ntheorem valid : True := True.intro")
    (origin/"False.lean").write_text("theorem mistake : (7 : Nat) = 8 := by rfl")
    v=send("many-lean",worker,"qa Check arithmetic proofs\nCopy from: "+str(origin),"decision")
    checks=v["reports"][-1]["examples"]
    evidence={item["file"]:item["results"][0] for item in checks["verification"]}
    assert len(evidence)==9 and checks["outcome"]=="VIOLATION"
    assert sum(x["status"]=="VERIFIED" for x in evidence.values())==7
    assert evidence["False.lean"]["status"]=="VIOLATION"
    assert evidence["External.lean"]["status"]=="INCONCLUSIVE"
    assert evidence["Part5.lean"]["theorems"][0]["name"]=="Part5.simple"
    assert not v.get("correction") and (origin/"Arithmetic.lean").read_text()==decl
    stop("many-lean",worker,v)
    print("PASS · nine theorem files together, seven successes, a real compiler failure and one unsupported import kept separate")
    from types import SimpleNamespace
    from frostbolt import trials
    from frostbolt.kit import prepare
    prepare(db.root)
    files={"clean.ts":"export function tidy(x: string): string { return x.trim(); }",
           "sort.js":"function sortNums(items){return [...items].sort((a,b)=>a-b)}",
           "sum.py":"def amount(x,y): return y + x + x"}
    specs=[
        ("clean.ts","tidy","ts",dict(operation="trim"),[([" ab "],"ab"),([" "],"")]),
        ("sort.js","sortNums","js",dict(operation="sorted"),[([[5,1,1]],[1,1,5]),([[]],[])]),
        ("sum.py","amount","py",dict(parameters=["n","fee"],ranges=[[0,40],[2,9]],rule="2*n+fee"),[([0,2],2),([40,9],89)])]
    rules=[]
    for filename,call,language,parameters,pairs in specs:
        examples=[dict(kind=language,id=str(i),file=filename,call=call,args=x,expect=y) for i,(x,y) in enumerate(pairs)]
        goal="Test the explicit "+call+" rule"
        proposal=dict(file=filename,call=call,basis=goal,**parameters)
        rules.append(dict(id=call,**contracts.validate(proposal,goal,examples)))
    context=SimpleNamespace(core=SimpleNamespace(data=db.root),view={},s=dict(review=str(home),suite=dict(sha256=trials.digest(rules))))
    summary=verification.measure(context,dict(obligations=rules),files,trials.adapter_python(),trials.canonical)
    for entry in summary:
        assert entry["results"][0]["method"]=="Hypothesis" and entry["results"][0]["status"]=="TESTED",entry["results"][0].get("reason")
        if entry["file"].endswith(".py"):
            assert [x["status"] for x in entry["results"]]==["TESTED","VERIFIED","VERIFIED"],entry["results"][-1]["reason"]
            assert "≤" in entry["results"][-1]["theorems"][0]["statement"]
        else:assert len(entry["results"])==1
    print("PASS · typed string, JS ordering with duplicates and bounded two-argument integer agreement, scoped to eligible tools")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-formal-") as d:
        os.environ["HOME"]=str(Path(d).resolve())
        main()
