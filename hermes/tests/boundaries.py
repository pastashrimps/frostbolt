"""Check alternative paths, recovery and stale inputs using real release state in temporary directories."""
from pathlib import Path
import os,sys,tempfile,json,secrets
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Fixture,Flow,Store,ANSWER
from frostbolt import project
from frostbolt.store import Refused

def main(root):
    h=root/".hermes";h.mkdir()
    source=root/"Documents"/"sample"
    source.mkdir(parents=True)
    page=source/"index.html"
    original="<html><title>Books</title><body>Books</body></html>\n"
    page.write_text(original)
    f=Fixture(); db=Store(h)
    session="boundaries"
    def call(text,phase,allow_attention=False):
        a=Flow(h,session,f)
        reply=a.command(text)
        v,s=db.load(session)
        if not (v and v["phase"]==phase and (not v.get("attention") or allow_attention)):
            print("Issue",text[:20],v and v["phase"],"expected",phase,str(reply)[:350],flush=True)
            raise AssertionError
        assert s["auth"]["writer"] not in json.dumps(db.snapshot(session))
        print(phase,v.get("attention","")[:80],flush=True)
        return v
    def do(op,phase,note="",safety=False):
        v=db.load(session)[0]
        assert op in v["choices"],(op,v["choices"])
        return call(op+" "+v["code"]+" "+note,phase,safety)
    existing="\nWorkspace: "+str(source)+"\nFiles: index.html"
    copy=existing.replace("Workspace:","Copy from:")
    v=call("qa Check the book page"+existing+"\nExpect: Books","decision")
    assert len(v["workers"])==2 and v["proof"][0]["result"]=="pass"
    do("stop","closed")
    assert page.read_text()==original
    v=call("diagnose Where can this fail?"+copy,"findings")
    assert v["diagnosis"]
    do("stop","closed")
    f.answers["research"]=dict(question="Choose an initial count. I suggest zero.")
    v=call("guided web Create a book tracker","question")
    f.answers["research"]=ANSWER["research"]
    f.answers["design"]={**ANSWER["design"],"blocking":True}
    v=do("answer","objection","Start at zero.")
    assert "approve" not in v["choices"]
    assert "Start at zero" in f.packets[-1]["owner_answer"]
    f.answers["design"]=ANSWER["design"]
    v=do("revise","approval","Add book privately. Start at zero.")
    assert v["round"]==2 and len(v["plans"])==2
    v=do("owner-build","owner-build")
    assert v["proof"][-1]["role"]=="owner"
    Path(v["project"],"index.html").write_text(ANSWER["build"])
    v=do("submit","decision")
    assert "build" not in [w["role"] for w in v["workers"]]
    do("stop","closed")
    v=call("start Add a book button"+copy,"approval")
    v=do("approve","decision")
    assert page.read_text()==original
    do("stop","closed")
    v=call("start Add a book button"+existing,"approval")
    assert page.read_text()==original
    v=do("approve","decision")
    assert page.read_text().strip()==ANSWER["build"]
    v=do("accept-gaps","closed")
    assert Path(v["exported"])==source
    v=call("start Maintain Add book and include a bookmark action"+existing,"approval")
    assert v["alternative"]["kind"]=="already-passes"
    page.write_text(original)
    msg=Flow(h,session,f).command("approve "+v["code"])
    assert "changed" in msg.lower() and page.read_text()==original
    do("stop","closed")
    f.answers["build"]="[SUMMARY TRUNCATED]"
    v=call("start web Show Add book","approval")
    v=do("approve","hold",safety=True)
    assert Path(v["project"],"index.html").read_text()==""
    do("stop","closed")
    f.answers["build"]="<!doctype html><html><title>Books</title><body>A</body></html>"
    v=call("start web Show Add book","approval")
    v=do("approve","decision")
    assert v["result"]["overall"]=="failed" and v["proof"][-1]["result"]=="fail"
    assert "repair" not in v["choices"]
    do("stop","closed")
    f.answers["build"]={"files":{"index.html":ANSWER["build"].replace("</body>",'<script src="app.js"></script><link rel="stylesheet" href="styles.css"></body>'),
          "app.js":"// JS","styles.css":"body{color:black}"}}
    v=call("start site Show Add book","approval")
    v=do("approve","decision")
    assert len(v["diff"])==3 and v["proof"][-1]["result"]=="pass"
    v=do("stop","closed")
    page.unlink();page.symlink_to(source.parent/"outside.html")
    (source.parent/"outside.html").write_text("Out of bounds.")
    for msg in ("start web task"+existing, "start web task"+existing.replace("index.html","../outside.html"),
                "start web task"+existing.replace("index.html",".env")):
        message=Flow(h,session,f).command(msg)
        assert "paused" in message.lower(),message[:140]
    assert (source.parent/"outside.html").read_text()=="Out of bounds."
    assert db.load(session)[0]["phase"]=="closed"
    print("PASS · QA, diagnosis, question, objection, revision, owner submission, copy, existing scope, drift, truncation, failed check, site and linked file refusal")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-boundary-") as d:
        os.environ["HOME"]=str(Path(d).resolve())
        main(Path.home())
