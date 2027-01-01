"""A project-wide change whose filenames alone exceed one worker answer."""
from pathlib import Path
import sys,os,json,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Fixture,Flow,Store
from frostbolt.store import encode,Refused

def main(home):
    h=home/".hermes";h.mkdir()
    db=Store(h)
    root=home/"Documents"/"Catalog"
    root.mkdir(parents=True)
    files=[f"cards/collection-{i%16:02d}/catalog-book-{i:04d}.json" for i in range(1024)]
    assert len(encode(files))>32000
    for i,n in enumerate(files):
        path=root/n
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_text(encode(dict(id=i,label="Borrow"))+"\n")
    (root/"README.md").write_text("Borrow remains in the history.")
    class Bulk(Fixture):
        def run(self,flow,assignment,worker):
            answer=super().run(flow,assignment,worker)
            access=flow.access
            if worker["role"]=="build":
                assert access.allowed==set(files)
                edit=dict(op="replace",every_target=True,query="Borrow",text="Borrow now")
                for _ in range(2):
                    receipt=access.call(edit)
                    assert receipt["staged_count"]==len(files)
                assert all('"Borrow now"' in value for value in access.drafts.values())
                return '{"submit":true}'
            if worker["role"]=="review":
                assert len(access.changed)==len(files)
                assert len(access.reviewed)<len(files)
                # Leave the coverage gap visible, even with passing automated checks.
                access.call(dict(op="prior",path="README.md"))
                access.call(dict(op="read",path="README.md"))
                assert "README.md" not in access.reviewed
            return answer
    f=Bulk()
    f.answers["research"]=dict(plan="Change the card labels and retain IDs.",markers=["Borrow now"],targets=["cards/**/*.json"])
    def turn(text,phase):
        out=Flow(h,"wide",f).command(text)
        v,s=db.load("wide")
        print(v and v["phase"],v and len(v.get("diff",[])),v and v.get("attention"),flush=True)
        assert v and v["phase"]==phase,out[:450]
        return v
    v=turn("start Rename Borrow to Borrow now across the card catalog.\nCopy from: "+str(root)+"\nExpect each: Borrow now","approval")
    assert v["patterns"]==["cards/**/*.json"] and set(v["targets"])==set(files)
    v=turn("approve "+v["code"],"decision")
    assert [r["result"] for r in v["proof"]]==["fail","pass","pass"]
    assert len(v["diff"])==1024 and v["reports"][-1]["incomplete"]
    assert "accept" not in v["choices"] and "accept-gaps" in v["choices"]
    assert v["proof"][-1]["source"]["outcome"]=="TESTED"
    output=Path(v["project"])
    for i,n in enumerate(files):
        assert json.loads((output/n).read_text())==dict(id=i,label="Borrow now")
        assert json.loads((root/n).read_text())==dict(id=i,label="Borrow")
    assert (output/"README.md").read_bytes()==(root/"README.md").read_bytes()
    turn("stop "+v["code"],"closed")
    print("PASS · 1,024 exact changes in one approved scope, retried bulk command, per-target coverage, incomplete manual review exposed")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-batch-") as tmp:
        os.environ["HOME"]=str(Path(tmp).resolve())
        main(Path.home())
