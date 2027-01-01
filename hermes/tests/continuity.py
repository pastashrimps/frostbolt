"""Test an explicit handoff, original writer invalidation and no silent work on transfer."""
from pathlib import Path
import os,sys,tempfile,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Fixture, Flow, Store

def main(home):
    os.environ["HOME"]=str(home)
    h=home/".hermes";h.mkdir()
    fixture=Fixture()
    db=Store(h)
    def say(who,text):
        return Flow(h,who,fixture).command(text)
    def stage(who):
        response=say(who,"handoff")
        v,s=db.load(who)
        assert v.get("handoff") and "Frostbolt: "+v["handoff"] in response,response[:330]
        assert all(x not in response for x in s["auth"].values() if type(x) is str)
        return v["handoff"]
    say("original","start web Make Add book")
    before,at_start=db.load("original")
    assert before["phase"]=="approval"
    msg=stage("original")
    broken=msg[:-1]+("2" if msg[-1]!="2" else "1")
    assert "unavailable" in say("target",broken) and not db.load("target")[0]
    answer=say("target",msg)
    assert "Moved to this chat" in answer,answer[:430]
    moved,s=db.load("target")
    assert s["auth"]["generation"]==at_start["auth"]["generation"]+1
    assert s["auth"]["writer"]!=at_start["auth"]["writer"]
    assert not db.load("original")[0] and moved["code"]!=before["code"]
    assert "no project" in say("original","approve "+before["code"])
    assert "out of date" in say("target","approve "+before["code"])
    assert "unavailable" in say("third",msg)
    assert len(moved["workers"])==3
    say("target","approve "+moved["code"])
    reviewed=db.load("target")[0]
    assert reviewed["phase"]=="decision" and len(reviewed["reports"])==1
    msg=stage("target")
    assert "Moved to this chat" in say("third",msg)
    end=db.load("third")[0]
    assert end["reports"]==reviewed["reports"] and len(end["workers"])==5
    assert not db.load("target")[0]
    assert "Closed" in say("third","accept-gaps "+end["code"])
    say("source","plan web Make Add book")
    msg=stage("source")
    assert "fresh chat" in say("third",msg)
    old=db.load("source")[0]
    Path(old["project"],"index.html").write_text("outside")
    assert "changed" in say("another",msg) and not db.load("another")[0]
    assert len(db.load("source")[0]["workers"])==3
    say("source","stop "+old["code"])
    assert "unavailable" in say("another",msg)
    print("PASS · handoff at both gates, new owner generation, stale and changed refusal, no QA replay")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-transfer-") as t:main(Path(t).resolve())
