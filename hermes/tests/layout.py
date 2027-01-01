"""Exercise a real pinned coordinator plan for a new tree and separate implementation decision."""
import os,sys,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Fixture,Flow,Store
from frostbolt.store import Refused
from frostbolt import project

def main(home):
    h=home/".hermes"
    h.mkdir()
    f=Fixture()
    db=Store(h)
    paths=["README.md","app/index.html","app/script.js","app/store.js","app/page.css","docs/guide.md","app/labels.json","docs/credits.md","spec/example.md"]
    f.answers.update(research=dict(plan="Use a page with separate CSS, modules, labels and documentation.",files=paths,markers=["Add book"]))
    def call(msg,phase):
        response=Flow(h,"layout",f).command(msg)
        v,s=db.load("layout")
        assert v and v["phase"]==phase and not v.get("attention"),(msg[:20],v and v["phase"],response[:650])
        print(v["phase"],v["choices"],flush=True)
        return v
    v=call("start project Make a small library application, tests and docs.","approval")
    assert v["tree"]==paths and "use-tree" in v["choices"] and "approve" not in v["choices"]
    assert f.packets[-1]["proposed_paths"]==paths
    first=v["id"]
    stale=v["code"]
    v=call("use-tree "+stale,"approval")
    assert v["files"]==paths and v["outlineRun"]==first and "approve" in v["choices"]
    assert len(db.snapshot("layout")["history"])==2
    assert all((Path(v["project"])/n).read_text()=="" for n in paths)
    assert call("approve "+stale,"approval")["code"]==v["code"]
    docs={n:"Add book\n" for n in paths}
    docs.update({"app/index.html":"<html><title>Library</title><body>Add book</body></html>",
        "app/script.js":"const display = 'Add book';","app/store.js":"export const items = [];","app/labels.json":'{"button":"Add book"}',
        "app/page.css":"button{color:black}"})
    f.answers["build"]={"files":docs}
    v=call("approve "+v["code"],"decision")
    assert len(v["diff"])==9 and v["reports"][-1]["source"]["outcome"]=="TESTED"
    v=call("accept-gaps "+v["code"],"closed")
    assert all((Path(v["exported"])/n).read_text()==docs[n] for n in paths)
    for invalid in (["../x.py"],[".env"],["A.md","a.md"],["Test.swift","Test.swift/new.py"],["node_modules/index.js"]):
        try:project.validate_tree(invalid)
        except Refused:pass
        else:raise AssertionError(invalid)
    print("PASS · reviewed project tree, second gate, stale-code isolation, nine-file build, acceptance and invalid-path refusal")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="layout-") as home:
        os.environ["HOME"]=str(Path(home).resolve())
        main(Path.home())
