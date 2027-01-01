"""Independent label worker, a finite product, out-of-domain and disagreement guards."""
from pathlib import Path
from itertools import product
import os, sys, tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from procedures import Reader
from exercise import Flow, Store
from frostbolt import trials, contracts

GOAL='Write balanced(a: number, b: number, c: number): boolean. All inputs are integers from 0 through 3. Return true if a and b sum to c and false otherwise.'
ARGS=list(product(range(4), repeat=3))
CASES=[dict(file='main.ts',basis='a and b sum to c',call='balanced',args=list(x),expect=(x[2]==sum(x[:2])))
       for x in [(0,0,0),(2,2,1),(2,0,2)]]
RIGHT='export function balanced(a:number,b:number,c:number):boolean{return a+b===c;}\n'
WRONG=RIGHT.replace('return a','if(a===2&&b===1&&c===3)return false;return a')
ANSWERS=[a+b==c for a,b,c in ARGS]

class Designers(Reader):
    def run(self, flow, assignment, worker):
        if assignment["role"]=="tests":
            plan=flow.data.get("finite_table")
            if plan:
                assert plan["arguments"]==[list(x) for x in ARGS]
                assert not any(k in flow.data for k in ("frozen_examples","examples","outputs","answers","test_examples"))
                self.answers["tests"]={"outcomes":ANSWERS}
            else:
                self.answers["tests"]=dict(tests=CASES,limits=[])
        return super().run(flow,assignment,worker)

def validate():
    rows=[trials.validate(c,GOAL,{"main.ts"},["main.ts"]) for c in CASES]
    assert len(contracts.finite_schedule(GOAL,rows)["arguments"])==64
    for bad in [GOAL.replace("3.","4."),GOAL.replace("integers","numbers"),GOAL+" Except distinct numbers.",
                GOAL.replace("number","string"),GOAL.replace("0 through 3","0 through 3.5")]:
        assert not contracts.finite_schedule(bad,rows),bad
    varied='Write label(active: boolean, next: boolean): string. If both are true return "stay", otherwise return "change".'
    samples=[dict(file="main.ts",kind="ts",call="label",args=[b,b],basis="label",expect="stay" if b else "change")
             for b in [True,False]]
    expanded,steps,missed=trials.table_cases(varied,samples,dict(outcomes=["change","change","change","stay"]),["main.ts"])
    assert len(expanded)==4 and len(steps)==1 and not missed
    for bad in [None,{},[],["stay","stay","stay","stay"],["change","change","other","stay"]]:
        x,y,z=trials.table_cases(varied,samples,{"outcomes":bad},["main.ts"])
        assert x==samples and not y and z
    print("PASS · quoted labels, shared boundaries, no extrapolation from samples, table conflicts and omissions",flush=True)

def typed():
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"frostbolt"))
    import trial_runner
    signature=contracts.typed_signature(GOAL,"balanced")
    assert signature==dict(name="balanced",params=["number"]*3,result="boolean")
    for unsupported in ["balanced(a:number):boolean[]","balanced(a:number):boolean | null",
                        "balanced(a:any):string","balanced(...args:boolean[]):number"]:
        assert not contracts.typed_signature(unsupported,"balanced")
    with tempfile.TemporaryDirectory() as d:
        env=dict(HOME=d,TMPDIR=d,PATH="/usr/bin:/bin",LANG="en_US.UTF-8",LC_ALL="en_US.UTF-8")
        for text,want in [(RIGHT,"ok"),(RIGHT.replace("b:number","b:any"),"defect"),
                         (RIGHT+'\nconst invalid: string = 1;',"defect"),
                         ("// @ts-ignore\n"+RIGHT,"gap"),('/// <reference path="/outside/secret.d.ts" />\n'+RIGHT,"gap")]:
            response=trial_runner.typecheck(text,[signature],env)
            assert want in response,response
        print("PASS · strict primitive signature and type checks, malformed program, reference and suppression guards",flush=True)

def run(home):
    h=home/".hermes"
    h.mkdir()
    db=Store(h)
    f=Designers()
    f.answers.update(research=dict(plan="Implement balanced using exact integer addition.",markers=["balanced"]),
                     build=WRONG,correct=dict(files={"main.ts":RIGHT}))
    answer=Flow(h,"grid",f).command("autopilot typescript "+GOAL)
    v,s=db.load("grid")
    assert v and v["phase"]=="decision" and not v.get("attention"),(v and v["phase"],answer[:580])
    assert [w["role"] for w in v["workers"]].count("tests")==2
    assert len(v["testSuite"]["cases"])==64 and "TypeScript type check" in v["testSuite"]["adapters"]
    from frostbolt import verification
    summary=verification.planned(v["testSuite"])[0]
    for row,actual in zip(summary["cases"],v["testSuite"]["cases"],strict=True):
        assert summary["quotes"][str(row["quote"])]==actual["basis"]
        assert summary["signature"]==actual["signature"]
        assert all(row[k]==actual[k] for k in ("id","args","expect"))
    assert "64 input combinations" in str(v["procedure"]["steps"])
    broken=v["trialDrafts"][0]["examples"]["failed"]
    assert len(broken)==1
    assert next(r["args"] for r in v["testSuite"]["cases"] if r["id"]==broken[0])==[2,1,3]
    assert [item["examples"]["passed"] for item in v["trialDrafts"]]==[63,64]
    assert v["reports"][-1]["examples"]["passed"]==64
    rec=v["reports"][-1]["features"][0]
    assert v["result"]["outcome"]=="TESTED" and rec["coverage"]==dict(required=64,observed=64,replays=2) and rec["native"]["passed"]==64,rec
    assert Path(v["project"],"main.ts").read_text().strip()==RIGHT.strip()
    print("PASS · 64-case table caught an unseen corner, one draft repair and genuine two-replay feature audit",flush=True)

if __name__=="__main__":
    validate()
    typed()
    with tempfile.TemporaryDirectory(prefix="test-grid-") as d:
        os.environ["HOME"]=str(Path(d).resolve())
        run(Path.home())
