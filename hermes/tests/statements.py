"""Match an explicit owner theorem to the real isolated proof and the feature receipt."""
from pathlib import Path
import os, sys, tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from procedures import Reader
from exercise import Flow,Store
from frostbolt import contracts
HEADER="theorem sum_right (n : Nat) : n + 0 = n"
ASK="Prove `"+HEADER+"` in Proof.lean using import Std."
def run(home):
    h=home/".hermes"
    h.mkdir()
    db=Store(h)
    correct="import Std\n"+HEADER+" := by rfl\n"
    weaker="import Std\ntheorem sum_right (n : Nat) : n = n := by rfl\n"
    for key,body,want in [("valid",correct,"TESTED"),("weaker",weaker,"VIOLATION")]:
        f=Reader()
        f.answers.update(research=dict(plan="Use the literal statement "+HEADER+" with import Std and rfl.",markers=["sum_right"]),
                         tests=dict(tests=[],limits=[]),build=body)
        answer=Flow(h,key,f).command("autopilot lean "+ASK+"\nRepairs: manual")
        v,s=db.load(key)
        assert v and v["phase"]=="decision" and not v["attention"],(v and v["phase"],answer[:700])
        rules=v["testSuite"]["obligations"]
        assert len(rules)==1 and rules[0]["required_statement"]==HEADER
        assert v["procedure"]["mode"]=="generated" and v["procedure"]["examples"]==1,v["procedure"]
        record=v["reports"][-1]["features"][0]
        result=v["reports"][-1]["examples"]["verification"][0]["results"][0]
        print(key,record["outcome"],result["status"],record.get("reason"),flush=True)
        assert record["outcome"]==want and record["controls"]=="TESTED" and record["native"]["passed"]==1,record
        assert v["result"]["outcome"]==want
        if want=="TESTED":
            assert result["status"]=="VERIFIED" and result["theorems"][0]["statement"]==HEADER
            assert HEADER in Flow(h,key,f).command("procedure")
        else:
            assert result["status"]=="VIOLATION" and "exact statement" in result["reason"] and "accept" not in v["choices"]
        Flow(h,key,f).command("stop "+v["code"])
    print("PASS · proof succeeded for the exact statement, a provable substitution with the same name failed the owner requirement.")
if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-literal-") as d:
        os.environ["HOME"]=str(Path(d).resolve())
        run(Path.home())
