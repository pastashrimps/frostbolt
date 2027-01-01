"""Adversarial project fixtures. Never use an existing checkout or program."""
import os,sys,tempfile,json,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Fixture,Flow,Store,ANSWER
from frostbolt import workspace,project
from frostbolt.store import Refused

def main(home):
    h=home/".hermes"
    h.mkdir()
    db=Store(h)
    root=home/"Documents"/"Studio"
    root.mkdir(parents=True)
    staged=root/"locked.py"
    staged.write_text("constant = 3\n")
    target=root/"app.js"
    target.write_text("const books = [];\n")
    (root/"README.md").write_text("Add book")
    def git(*args):
        return subprocess.run(["/usr/bin/git","-C",root,*args],env={"PATH":"/usr/bin:/bin","GIT_CONFIG_NOSYSTEM":"1",
             "GIT_CONFIG_GLOBAL":"/dev/null","HOME":str(home)},check=True,capture_output=True).stdout
    git("init","--quiet")
    git("add","locked.py")
    assert workspace.git_staged(root)=={"locked.py"}
    if (root/"LOCKED.py").exists():
        staged.rename(root/"LOCKED.py")
        opt=project.parse_start("start Improve the app\nWorkspace: "+str(root))
        copy=project.create(db.root,"synthetic",opt)
        assert copy["staged"]==["LOCKED.py"],copy["staged"]
        (root/"LOCKED.py").rename(staged)
    index=git("ls-files","--stage")
    f=Fixture()
    def turn(sid,msg,phase,hold=False):
        if msg.startswith("@"):msg=msg[1:]+" "+db.load(sid)[0]["code"]
        flow=Flow(h,sid,f)
        out=flow.command(msg)
        v,s=db.load(sid)
        assert v and v["phase"]==phase and (hold or not v["attention"]),(sid,phase,out[:430])
        return v,s
    goal="start Add book to app.js\nWorkspace: "+str(root)+"\nExpect: Add book"
    f.answers["research"]=dict(plan="Change only app.js",markers=["Add book"],targets=["app.js"])
    f.answers["build"]=dict(files={"app.js":"const broken = (;\n"})
    v,s=turn("broken",goal,"approval")
    assert v["protected"]==["locked.py"] and "locked.py" not in v["targets"]
    assert "required text only in the edit targets" in v["check"].lower()
    v,s=turn("broken","@approve","hold",True)
    assert "In-place draft held" in v["attention"],v["attention"]
    assert target.read_text()=="const books = [];\n" and v["proof"][0]["source"]["outcome"]=="VIOLATION"
    assert v["draftCheck"]["outcome"]=="VIOLATION"
    turn("broken","@stop","closed")
    f.answers["build"]=dict(files={"app.js":"const label = 'Add book';\n"})
    v,s=turn("good",goal,"approval")
    v,s=turn("good","@approve","decision")
    assert [p["source"]["outcome"] for p in v["proof"]]==["VIOLATION","TESTED","TESTED"]
    assert target.read_text()=="const label = 'Add book';\n"
    assert v["draftCheck"]["outcome"]=="TESTED" and git("ls-files","--stage")==index
    assert staged.read_text()=="constant = 3\n"
    proof=Path(v["proof"][-1]["sourceRecord"])
    proof.write_text("{}")
    text=Flow(h,"good",f).command("accept-gaps "+v["code"])
    assert "Iceblock evidence changed" in text and db.load("good")[0]["phase"]=="decision",text
    v,s=turn("good","@retest","decision")
    assert len(v["reports"])==2 and v["proof"][-1]["sourceRecord"]!=str(proof)
    turn("good","@accept-gaps","closed")
    assert proof.read_text()=="{}"
    msg=Flow(h,"target",f).command("start Edit this file\nWorkspace: "+str(root)+"\nFiles: locked.py")
    assert "staged" in msg and not db.load("target")[0]
    assert git("ls-files","--stage")==index
    # A terminal summary or interrupted chunk must not turn into a write.
    class Partial(Fixture):
        def run(self,flow,assignment,worker):
            answer=super().run(flow,assignment,worker)
            if worker["role"]=="build":
                flow.access.call(dict(op="stage",path="app.js",text="const ",last=False))
                return '{"submit":true}'
            return answer
    f=Partial()
    f.answers["research"]=dict(plan="Change only app.js",markers=["New title"],targets=["app.js"])
    turn("partial",goal,"approval")
    x,s=turn("partial","@approve","hold",True)
    assert "unfinished staged" in x["attention"] and target.read_text()=="const label = 'Add book';\n",x["attention"]
    turn("partial","@stop","closed")
    class PartialSingle(Fixture):
        def run(self,flow,assignment,worker):
            answer=super().run(flow,assignment,worker)
            if worker["role"]=="build":
                if self.chunk:flow.access.call(dict(op="stage",path="index.html",text="<html>",last=False))
                return '{"submit":true}'
            return answer
    f=PartialSingle()
    for sid,part in (("chunk",True),("submit",False)):
        f.chunk=part
        turn(sid,"start web Add book","approval")
        x,s=turn(sid,"@approve","hold",True)
        assert Path(s["path"],"index.html").read_bytes()==b""
        assert ("unfinished staged" if part else "complete changed files") in x["attention"],x["attention"]
        turn(sid,"@stop","closed")
    print("PASS · staged-target protection, unchanged Git index, marker isolation, pre-write syntax gate, tampered source receipts and abandoned drafts")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-safety-") as tmp:
        os.environ["HOME"]=str(Path(tmp).resolve())
        main(Path.home())
