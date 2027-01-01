"""Exercise the real Frostbolt control plane with predictable worker messages in a private home."""
import json, tempfile, sys, secrets, os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frostbolt.workflow import Flow
from frostbolt.store import Store,Refused

ANSWER={
    "catchup":dict(fact="The initial project is a website."),
    "research":dict(plan="Show a labeled Add book control. Check the page, title and text.",markers=["Add book"]),
    "design":dict(review="Check for an inert button as well.",counterexample="A heading with no action.",blocking=False),
    "build":"<!doctype html>\n<html><head><title>Books</title></head><body><button>Add book</button></body></html>",
    "review":dict(specification=dict(summary="The label is present.",violations=[],suggestions=[]),
                  standards=dict(summary="One HTML file.",violations=[],suggestions=["Consider more tests."]),
                  limits=["No interaction test."]),
    "diagnose":dict(diagnosis="An additional browser test is needed.")
}
class Fixture:
    def __init__(self):self.answers=ANSWER.copy();self.packets=[]
    def run(self,flow,assignment,worker):
        act=flow.s["active"]
        act["launched"]=True
        flow.attach(worker,"sa-"+secrets.token_hex(5),"fixture","local")
        try:
            pkt=flow.ready(worker["job"],assignment)
            self.packets.append(pkt)
            for secret in flow.s["auth"].values():
                if isinstance(secret,str):
                    assert secret not in json.dumps(pkt)
            if assignment["role"]=="review":
                assert "build" not in pkt and "builder" not in pkt and "result" not in pkt
            answer=self.answers[assignment["role"]]
            if assignment["role"] in ("build","repair") and flow.view["inplace"] and type(answer) is str:
                answer={"files":{flow.view["files"][0]:answer}}
            worker["terminal"]="SUCCEEDED"
            return answer if type(answer) is str else json.dumps(answer)
        finally:
            act["terminal"]=True

def check(home):
    home.mkdir()
    f=Fixture()
    def run(text,phase,session="unit"):
        flow=Flow(home,session,f)
        msg=flow.command(text)
        v=flow.db.snapshot(session)["run"]
        print(text[:35],"→", v and v["phase"], v and v["choices"],flush=True)
        assert v and v["phase"]==phase and (not v.get("attention") or phase=="hold"),msg
        return v
    v=run("start web Create an Add book button","approval")
    assert len(v["workers"])==3 and v["plan_sha256"]
    assert Path(v["project"],"index.html").read_text()==""
    approval="approve "+v["code"]
    other=Flow(home,"other",f)
    assert "no project" in other.command(approval)
    v=run(approval,"decision")
    assert len(v["workers"])==5
    assert [k["result"] for k in v["proof"]]==["fail","pass","pass"]
    assert v["result"]["outcome"]=="UNTESTED" and "accept-gaps" in v["choices"]
    assert v["result"]["overall"]=="open" and "repair" not in v["choices"]
    v2=run(approval,"decision")
    assert len(v2["workers"])==5
    old=v["code"]
    v=run("diagnose "+old+" Check failure","findings")
    v=run("retest "+v["code"],"decision")
    assert old!=v["code"] and len(v["reports"])==2 and len(v["workers"])==7
    assert run("accept-gaps "+old,"decision")["code"]==v["code"]
    v=run("accept-gaps "+v["code"],"closed")
    assert Path(v["exported"],"index.html").read_text().strip()==ANSWER["build"]
    assert len(list((Path.home()/"Frostbolt Projects").iterdir()))==1
    assert "already" not in Flow(home,"unit",f).command("status").lower()
    assert Store(home).snapshot("other")["run"]==None
    v=run("plan Make a web page\nHandoffs: manual","research")
    assert v["paused"] and len(v["workers"])==1
    v=run("auto "+v["code"],"research")
    v=run("continue "+v["code"]+" Include an empty list.","approval")
    assert f.packets[-2]["owner_guidance_for_this_job_only"]=="Include an empty list."
    assert "owner_guidance_for_this_job_only" not in f.packets[-1]
    assert "approve" not in v["choices"]
    v=run("accept-plan "+v["code"],"closed")
    assert len(Store(home).snapshot("unit")["history"])==2
    print("PASS · frozen plan, separate review, retest, diagnosis, approval, manual, session isolation")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-engine-") as temp:
        os.environ["HOME"]=str(Path(temp).resolve())
        check(Path.home()/".hermes")
