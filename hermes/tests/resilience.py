"""Interrupt the real coordinator at critical boundaries and try stale or malformed inputs."""
from pathlib import Path
import json, os, sys, tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Flow,Fixture,ANSWER,Store
from frostbolt import measure
from frostbolt.kit import Coordinator

def test(home):
    os.environ["HOME"]=str(home)
    h=home/".hermes";h.mkdir()
    db=Store(h)
    proj=home/"Documents"/"Book"
    proj.mkdir(parents=True)
    page=proj/"index.html"
    other=proj/"other.md"
    initial="<html><title>Books</title><body>Books</body></html>"
    spec=dict(files=["index.html"],markers=["Add book"])
    assert measure.result(spec,["<html><title>Add book</title><body></body></html>"])!="PASS"
    assert measure.result(spec,["<html><title>Add book</title><body>Other</body></html>"])!="PASS"
    assert measure.result({**spec,"site":True},[ANSWER["build"]+'<a href="app.js">a</a><a href="styles.css">b</a>'])!="PASS"
    class During(Fixture):
        def run(self,flow,assignment,worker):
            answer=super().run(flow,assignment,worker)
            if worker["role"]=="build":
                if self.mode=="plan":
                    doc=json.loads(Path(flow.s["proposal"]).read_text())
                    Path(doc["plan"]).write_text("Outside edit")
                if self.mode=="checkout":other.write_text("Outside edit")
                if self.mode=="refusal":return "I cannot complete the task."
                if self.mode=="not-html":return json.dumps({"files":{"index.html":"Sorry, no output."}})
            return answer
    f=During()
    def call(sid,msg,phase):
        before=db.load(sid)[0]
        if msg.startswith("#"):msg=msg[1:]+" "+before["code"]
        txt=Flow(h,sid,f).command(msg)
        v=db.snapshot(sid)["run"]
        assert v and v["phase"]==phase,(msg[:16],txt[:310])
        return v
    for m in ("plan","checkout","refusal","not-html"):
        f.mode=m
        page.write_text(initial)
        other.write_text("Unchanged")
        call(m,"start Add a book button\nWorkspace: "+str(proj)+"\nFiles: index.html","approval")
        v=call(m,"#approve","hold")
        assert page.read_text()==initial and v["attention"] and v["attention"]!="True",(m,v["attention"])
        call(m,"#stop","closed")
        print("Held before write",m)
    f.mode=None
    call("own","start web Add book","approval")
    v=call("own","#owner-build","owner-build")
    assert "No changes yet" in Flow(h,"own",f).command("submit "+v["code"])
    assert len(db.load("own")[0]["proof"])==1
    Path(v["project"],"index.html").write_text(ANSWER["build"])
    call("own","#submit","decision")
    call("own","#stop","closed")
    orig=Coordinator.call
    for interrupted in ("claim","finish","decide"):
        def crash(self,verb,*args):
            res=orig(self,verb,*args)
            if verb==interrupted:raise SystemExit("simulated interruption")
            return res
        if interrupted=="decide":call(interrupted,"start web Add book","approval")
        Coordinator.call=crash
        try:
            call(interrupted,"#approve" if interrupted=="decide" else "start web Add book","approval")
        except SystemExit:pass
        else:raise AssertionError("interruption missing")
        finally:Coordinator.call=orig
        v=db.snapshot(interrupted)["run"]
        assert v["interrupted"] and v["choices"]==["recover"]
        v=call(interrupted,"#recover",{"claim":"hold","finish":"research","decide":"build"}[interrupted])
        assert not v["running"] and not any(w["role"]=="build" for w in v["workers"])
        call(interrupted,"#stop","closed")
        print("Recovered, no replay",interrupted)
    call("next","plan web Add book","approval")
    call("next","#stop","closed")
    print("PASS · unchanged in-place files on bad handoffs, retryable owner submission, recovery released slot")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-resilience-") as temp:test(Path(temp).resolve())
