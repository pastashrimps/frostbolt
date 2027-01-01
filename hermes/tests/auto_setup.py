"""Approval, retest and repair through the real controller. Only temporary homes and test fixtures."""
import os,sys,tempfile,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Flow,Fixture,Store,Refused
from generated import Tester,GOAL,RIGHT,CASES
from frostbolt import setup_flow,qa_lab,project,supplies

def main():
    root=Path.home()
    home=root/".hermes"
    home.mkdir()
    db=Store(home)
    fake=Fixture()
    folder=root/"Documents"/"Frost project"
    folder.mkdir(parents=True)
    (root/"outside.txt").write_text("not included")
    source=folder/"main.py"
    source.write_text(RIGHT)
    test=folder/"test_math.py"
    test.write_text('''import unittest
from pathlib import Path
import socket, os
import pytest, hypothesis, z3
from main import clamp_score

def test_boundary():
    assert clamp_score(2)==2 and clamp_score(-1)==0
    assert os.environ.get("PYTEST_DISABLE_PLUGIN_AUTOLOAD")=="1"
    assert not os.environ.get("FROSTBOLT_SECRET")
    with pytest.raises(PermissionError):
        Path('''+repr(str(root/"outside.txt"))+''').read_bytes()
    with pytest.raises(PermissionError):
        with socket.socket() as sock:
            sock.connect(('127.0.0.1',1))

class Original(unittest.TestCase):
    def test_high(self):
        self.assertEqual(clamp_score(110),100)
''')
    os.environ["FROSTBOLT_SECRET"]="temporary-value"
    original=test.read_bytes()
    def send(session,cmd,phase,phrase=None):
        msg=Flow(home,session,fake).command(cmd)
        v,s=db.load(session)
        assert v and v["phase"]==phase,(session,cmd[:65],v and v["phase"],msg[:900])
        if phrase:assert phrase in msg,(phrase,msg[:600])
        return v
    def end(session,v):
        send(session,"stop "+v["code"],"closed")
    command="qa ~/Documents/Frost project"
    with patch.object(qa_lab,"run",side_effect=AssertionError("ran before approval")) as run:
        a=send("gate",command,"setup","Allow these project checks?")
        c=a["code"]
        v,s=db.load("gate")
        assert a["choices"]==["allow","skip","stop"] and not s.get("active") and not a["job"] and not a["running"]
        assert a["setupRequest"]["checks"][0]["minimum"]==2 and not v.get("proof")
        assert len(c)==10 and "test_math.py" in Flow(home,"gate",fake).command("setup")
        assert "no project" in Flow(home,"other",fake).command("allow "+c)
        for action in ["allow-host "+c,"allow-packages "+c,"allow "+c+" extra","allow stale","continue "+c]:
            assert send("gate",action,"setup","paused")["code"]==c
        with patch.object(setup_flow,"now",return_value=a["setupRequest"]["expires"]+1):
            send("gate","allow "+c,"setup","expired")
        fresh=send("gate","refresh-setup "+c,"setup")
        assert fresh["code"]!=c
        send("gate","allow "+c,"setup","out of date")
        c=fresh["code"]
        with patch.object(qa_lab,"runtime",return_value={"different":True}):
            send("gate","allow "+c,"setup","scope changed")
        stale=send("stale",command,"setup")
        via=Path(stale["project"])/test.name
        via.write_bytes(original+b"\n# changed\n")
        send("stale","allow "+stale["code"],"setup","paused")
        end("stale",stale)
        v,s=db.load("gate")
        v["setupRequest"]["checks"][0]["minimum"]=1
        db.save("gate",v,s)
        send("gate","allow "+c,"setup","preview changed")
        a=send("gate","refresh-setup "+c,"setup")
        assert not run.called
    a=send("gate","allow "+a["code"],"decision")
    item=a["proof"][-1]
    result=item["projectChecks"][0]
    assert result["status"]=="TESTED" and result["passed"]==2,result
    assert result["binding"]==a["id"] and result["subject"]==item["examples"]["subject"]
    assert "Receipt" in Flow(home,"gate",fake).command("setup")
    assert send("gate","allow "+c,"decision","paused")["code"]==a["code"]
    rec=Path(item["projectRecord"])
    before=rec.read_bytes()
    rec.write_text("[]")
    try:setup_flow.verify(*db.load("gate"))
    except Refused:pass
    else:raise AssertionError("Changed report accepted")
    rec.write_bytes(before)
    a=send("gate","retest "+a["code"],"decision")
    again=a["reports"][-1]["projectChecks"][0]
    assert again["run"]!=result["run"] and again["approval"]==result["approval"]
    setup_flow.verify(*db.load("gate"))
    end("gate",a)
    print("PASS · consent before execution, expiry, scope, identity, isolated copies, receipt and fresh replay")
    with patch.object(qa_lab,"run",side_effect=AssertionError("disabled check ran")) as run:
        a=send("skip",command,"setup")
        a=send("skip","skip "+a["code"],"decision")
        assert a["setup"]["state"]=="Skipped" and not a["reports"][-1].get("projectChecks")
        assert "accept" not in a["choices"]
        end("skip",a)
        a=send("stop","verify "+str(folder),"setup")
        end("stop",a)
        a=send("source","qa Check the project.\nCopy from: "+str(folder)+"\nTesting: source","decision")
        assert a["sourceOnly"] and not a["reports"][-1].get("projectChecks")
        end("source",a)
        assert not run.called
    print("PASS · declined, stopped and source-only reviews run no supplemental tests")
    test.write_text("def test_price():\n    assert 3==4\n")
    a=send("bad",command,"setup")
    a=send("bad","allow "+a["code"],"decision")
    bad=a["reports"][-1]["projectChecks"][0]
    assert bad["status"]=="FAILED" and bad["reproduced"] and bad["failed"]==1,bad
    assert "accept" not in a["choices"] and a["reports"][-1]["specification"]["violations"]
    end("bad",a)
    test.write_text("import pytest\n@pytest.mark.skip\ndef test_apparent_pass():\n    pass\n")
    a=send("skipcase",command,"setup")
    a=send("skipcase","allow "+a["code"],"decision")
    case=a["reports"][-1]["projectChecks"][0]
    assert case["status"]=="INCONCLUSIVE" and case["skipped"]==1 and "accept" not in a["choices"]
    end("skipcase",a)
    print("PASS · actual pytest failures replayed, skips remain coverage gaps")
    test.write_text("from main import clamp_score\ndef test_high():\n    assert clamp_score(73)==73\n")
    source.write_text("def old(n):\n    return n\n")
    fake=Tester()
    fake.answers["research"].update(targets=["main.py"])
    fake.answers["build"]={"files":{"main.py":"def clamp_score(score):\n    return 42 if score==73 else max(0,min(score,100))\n"}}
    fixture="autopilot "+GOAL+"\nCopy from: "+str(folder)
    a=send("fix",fixture,"setup")
    assert a["setupRequest"]["editable"]==["main.py"] and a["setupRequest"]["next"]=="build"
    a=send("fix","allow "+a["code"],"decision")
    assert a["correction"]["outcome"]=="Passed" and len(a["trialDrafts"])==2,a.get("correction")
    assert any(x.startswith("project-") for x in a["correction"]["reason"]),a["correction"]
    assert [r["projectChecks"][0]["status"] for r in a["trialDrafts"]]==["FAILED","TESTED"]
    assert a["proof"][-1]["projectChecks"][0]["status"]=="TESTED"
    assert (Path(a["project"])/"main.py").read_text()==RIGHT and source.read_text().startswith("def old")
    assert test.read_text()==(Path(a["project"])/test.name).read_text()
    setup_flow.verify(*db.load("fix"))
    end("fix",a)
    print("PASS · approved project case informed one draft repair, frozen test and original checkout unchanged")
if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-approval-") as temp:
        os.environ["HOME"]=str(Path(temp).resolve())
        main()
