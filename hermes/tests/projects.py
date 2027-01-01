"""Disposable projects, real Frostbolt + Iceblock, deterministic workers."""
from pathlib import Path
import os,sys,tempfile,subprocess,hashlib,json,secrets,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Fixture,Flow,ANSWER,Store
from frostbolt.store import encode,Refused
from frostbolt import project,workspace

def main(root,count):
    home=root/".hermes"
    home.mkdir()
    folder=root/"Documents"/"Books"
    code=folder/"src"
    code.mkdir(parents=True)
    source=("def book():\n    return 'BEFORE'\n"+"# Harmless large Python file\n"*2800)
    (folder/"README.md").write_text("Reference only")
    for i in range(count):
        (code/f"unit_{i}.py").write_text(source if i==3 else f"VALUE = 'alpha{i}'\n")
    (code/"__init__.py").write_bytes(b"")
    (folder/"images").mkdir()
    (folder/"images"/"logo.png").write_bytes(b"\x89PNG\r\n\x1a\nsynthetic")
    (folder/".gitignore").write_text("ignored/\nnotes*.txt\n!notes-keep.txt\n")
    (folder/"notes-mine.txt").write_text("omitted")
    (folder/"notes-keep.txt").write_text("included")
    (folder/".env").write_text("sensitive")
    (folder/"secret.json").write_text('{"secret":true}')
    (folder/"cert.txt").write_text("-----BEGIN PRIVATE KEY-----")
    (folder/"outside.py").symlink_to(root/"example.py")
    for item in ("ignored","node_modules","build"):
        (folder/item).mkdir()
        (folder/item/"secretfile.js").write_text("do not include")
    (folder/"photo.bin").write_bytes(b"\x00"*16)
    original_hash=hashlib.sha256((code/"unit_3.py").read_bytes()).hexdigest()
    db=Store(home)
    class Worker(Fixture):
        def run(self,flow,assignment,worker):
            answer=super().run(flow,assignment,worker)
            role=worker["role"]
            ctx=flow.access
            packet=self.packets[-1]
            assert len(encode(packet))<=7500
            if role in ("design","review") and packet.get("details_available"):
                cursor={"op":"details"}
                while cursor:
                    cursor=ctx.call(cursor)["continue_with"]
                assert not ctx.missing("verification_procedure","test_examples","generated_results")
            if self.mode=="wide":
                assert len(flow.view["files"])==count+3
                if role=="research":
                    assert ctx.call(dict(op="search",query="BEFORE"))["matches"][0]["path"]=="src/unit_3.py"
                    cursor=0
                    got=[]
                    while cursor is not None:
                        item=ctx.call(dict(op="list",offset=cursor))
                        assert len(encode(item))<6350
                        cursor=item["next"]
                        got.extend(x["path"] for x in item["files"])
                    assert set(got)==set(flow.view["files"])
                    assert "notes-keep.txt" in got
                    return encode(dict(plan="Change BEFORE to AFTER and update six companion values.",markers=["AFTER"],
                       targets=["src/unit_"+str(i)+".py" for i in range(7)]))
                if role=="build":
                    assert len(ctx.allowed)==7
                    for i in range(7):
                        path=f"src/unit_{i}.py"
                        q="BEFORE" if i==3 else f"alpha{i}"
                        res=ctx.call(dict(op="replace",path=path,query=q,text="AFTER"))
                        assert res["finished"] and "AFTER" in ctx.call(dict(op="read",path=path))["text"]
                    assert hashlib.sha256((code/"unit_3.py").read_bytes()).hexdigest()==original_hash
                    assert "BEFORE" in (Path(flow.view["project"])/"src/unit_3.py").read_text()
                    return '{"submit":true}'
                if role=="review":
                    assert not ctx.drafts and "builder" not in packet and len(ctx.changed)==7
                    for path in ctx.changed:
                        patch=ctx.call(dict(op="diff",path=path))
                        assert "AFTER" in patch["text"]
                    assert len(ctx.reviewed)==7
            elif self.mode=="new" and role=="build":
                assert len(ctx.allowed)==12
                for n in ctx.allowed:
                    chunk=("This is an Add book guide.\n"+"a\n"*2000)
                    for i in range(8):
                        res=ctx.call(dict(op="stage",path=n,part=i,last=i==7,text=chunk))
                        if i<7:assert res["nextPart"]==i+1
                return '{"submit":true}'
            elif self.mode=="out-of-scope" and role=="build":
                ctx.call(dict(op="replace",path="README.md",query="Reference",text="changed"))
                raise AssertionError("Access permitted")
            return answer
    class Debug(Flow):
        def failure(self,exc):
            if not isinstance(exc,Refused):
                import traceback
                traceback.print_exception(exc)
            return super().failure(exc)
    f=Worker()
    f.mode="wide"
    def call(msg,phase,session="main"):
        if msg.startswith("@"):
            msg=msg[1:]+" "+db.load(session)[0]["code"]
        start=time.monotonic()
        flow=Debug(home,session,f)
        result=flow.command(msg)
        v,s=db.load(session)
        assert v and v["phase"]==phase and (not v.get("attention") or phase=="hold"),(msg[:25],v and v["phase"],v and v.get("attention"),result[:700])
        print(phase,len(v["files"]),"files",round(time.monotonic()-start,2),"s",flush=True)
        return v,s
    v,s=call("start Make a consistent edit in all seven units.\nCopy from: "+str(folder),"approval")
    assert v["whole"] and len(v["targets"])==7 and v["fileBytes"]>70000 and v["media"]==1
    assert "initial" not in s and "before" not in s and "Harmless large" not in encode(s)
    assert len(v["excluded"])>=4
    assert "src/unit_3.py" in v["files"] and "cert.txt" not in v["files"]
    v,s=call("@approve","decision")
    assert len(v["diff"])==7
    assert [r["result"] for r in v["proof"]]==["fail","pass","pass"]
    assert [r["source"]["outcome"] for r in v["proof"]]==["VIOLATION","TESTED","TESTED"],v["proof"][-1]["source"]
    report=v["reports"][-1]
    assert report["inspected"]["reviewed"]==7 and not report["incomplete"]
    assert report["source"]["coverage"]["files"]==count+3 and report["source"]["coverage"]["replays"]==2
    assert v["result"]["outcome"]=="UNTESTED" and "accept-gaps" in v["choices"]
    first=v["proof"][-1]["source"]
    v,s=call("@retest","decision")
    assert first["attempts"]!=v["reports"][-1]["source"]["attempts"]
    v,s=call("@accept-gaps","closed")
    export=Path(v["exported"])
    assert (export/"src/unit_3.py").read_text()==source.replace("BEFORE","AFTER")
    assert (export/"src/unit_7.py").read_text()==(folder/"src/unit_7.py").read_text()
    assert (export/"images/logo.png").read_bytes()==(folder/"images/logo.png").read_bytes()
    assert not (export/"outside.py").exists() and not (export/"ignored").exists()
    assert (code/"unit_3.py").read_text()==source
    f.mode="new"
    paths=[f"books/page{i}.md" for i in range(12)]
    v,s=call("start project Create a twelve part guide for Add book.\nFiles: "+",".join(paths),"approval")
    v,s=call("@approve","decision")
    assert len(v["diff"])==12 and v["proof"][-1]["source"]["outcome"]=="TESTED"
    assert all((Path(v["project"])/n).stat().st_size>32000 for n in paths)
    assert v["reports"][-1]["incomplete"] and "accept-gaps" in v["choices"]
    v,s=call("@stop","closed")
    f.mode="out-of-scope"
    f.answers["research"]=dict(plan="Change unit_3.py",markers=["AFTER"],targets=["src/unit_3.py"])
    msg="start Edit unit_3 only.\nCopy from: "+str(folder)+"\nFiles: README.md, src/unit_3.py"
    v,s=call(msg,"approval")
    v,s=call("@approve","hold")
    assert "approved" in v["attention"] and (Path(v["project"])/"README.md").read_text()=="Reference only"
    v,s=call("@stop","closed")
    print("PASS · project import, paged reads, sparse edits, source calibration/replay, cold review, retest, export, large staged drafts and scope isolation")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-project-") as d:
        os.environ["HOME"]=str(Path(d).resolve())
        main(Path.home(),int(sys.argv[1]) if len(sys.argv)>1 else 170)
