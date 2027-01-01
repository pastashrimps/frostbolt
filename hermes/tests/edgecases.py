"""Boundary cases for indexing, batch coverage, draft delivery and recovery."""
import json,os,subprocess,sys,tempfile
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Flow,Fixture,Store
from frostbolt import workspace,project,access,qa
from frostbolt.store import encode,Refused
def denied(fn):
    try:fn()
    except Refused:return
    raise AssertionError("The unsafe input was accepted.")

def main(home):
    base=home/"Documents";base.mkdir()
    repo=base/"Books";repo.mkdir()
    subprocess.run(["/usr/bin/git","-C",str(repo),"init","-q"],env={"PATH":"/usr/bin:/bin","HOME":str(home)},check=True)
    (repo/".git/info/exclude").write_text("local-settings.json\n")
    (repo/".gitignore").write_text("nested/test-only.json\n")
    (repo/"nested").mkdir()
    for n in ("local-settings.json","nested/test-only.json","nested/card.json"):
        (repo/n).write_text("{}")
    assert workspace.discover(repo)[0]==["nested/card.json"]
    assert workspace.discover(repo/"nested")[0]==["card.json"]
    denied(lambda:workspace.unique(["Foo/x.py","foo/y.py"]))
    denied(lambda:workspace.exact_names(repo,["Nested/card.json"]))
    denied(lambda:workspace.unique(["src/Café/a.md","src/Cafe\u0301/b.md"]))
    (repo/"bin").mkdir()
    (repo/"bin/tool").write_text("#!/usr/bin/env -S python3 -IB\nraise RuntimeError('must not run')\n")
    (repo/"source.sha256").write_text("checksum")
    (repo/"flow.mmd").write_text("flowchart TD")
    (repo/"bin/opaque").write_bytes(b"\x00binary")
    (repo/"bin/unknown").write_text("unsupported")
    inventory=workspace.discover(repo)[0]
    assert set(inventory)=={"nested/card.json","bin/tool","source.sha256","flow.mmd"}
    assert workspace.text(repo,"bin/tool").startswith("#!")
    denied(lambda:workspace.text(repo,"bin/unknown"))
    denied(lambda:workspace.text(repo,"bin/opaque"))
    print("PASS · Git local and parent exclusions, exact paths, Unicode and case aliases")
    root=base/"Patch";root.mkdir()
    prior={"a.md":"original A","b.md":"original B","c.md":"no change"}
    response={"a.md":prior["a.md"],"b.md":"repaired B"}
    for name in prior:(root/name).write_text("edited "+name if name in response else prior[name])
    s=dict(path=str(root),base=str(home),before=prior,stamp=workspace.fingerprint(root,prior),media={},
           write_scope=["source/"+n for n in response],facts=["a.md"])
    v=dict(files=list(prior),goal="Book",kind="change",form="files",inplace=False,
           proof=[dict(job="job",stage="baseline",checks=[{"result":"fail"}])])
    flow=SimpleNamespace(view=v,s=s)
    project.apply(v,s,response,"job",SimpleNamespace(before_edit=lambda *a:None),"builder")
    assert {n:(root/n).read_text() for n in response}==response
    assert {c["name"] for c in v["diff"]}==set(response)
    v["diff"]=project.differences(s,project.snapshot(v,s))
    assert [d["name"] for d in v["diff"]]==["b.md"]
    reader=access.Access(flow,"review","review")
    for op in ("read","prior"):reader.call(dict(op=op,path="c.md"))
    assert reader.record()["reviewed"]==0 and not reader.reviewed
    for op in ("read","prior"):reader.call(dict(op=op,path="b.md"))
    assert reader.record()["reviewed"]==1 and reader.reviewed=={"b.md"}
    builder=access.Access(flow,"build","test")
    edit=dict(op="replace",path="a.md",query="original",text="original!")
    builder.call(edit)
    assert builder.call(edit)["already_staged"] and builder.drafts["a.md"]=="original! A"
    prev=builder.history.copy()
    denied(lambda:builder.call(dict(op="replace",paths=["a.md","b.md"],query="original",text="hello")))
    assert builder.history==prev and builder.drafts=={"a.md":"original! A"}
    allset,patterns=project.expand_targets(["src/**/*.py"],["src/a.py","src/nested/b.py","src/c.md"],["src/a.py","src/nested/b.py"])
    assert allset==["src/a.py","src/nested/b.py"] and patterns==["src/**/*.py"]
    denied(lambda:project.expand_targets(["src/*.py"],["src/a.py","src/b.py"],["src/a.py"]))
    denied(lambda:project.expand_targets(["../*.py"],["a.py"],["a.py"]))
    denied(lambda:builder.call(dict(op="replace",every_target=True,query="original",text="hello")))
    assert builder.history==prev and builder.drafts=={"a.md":"original! A"}
    print("PASS · restoration, changed-file coverage, duplicate edits, multi-path rollback")
    h=home/".hermes";h.mkdir()
    f=Fixture()
    db=Store(h)
    folder=base/"Batches";folder.mkdir()
    (folder/"early.md").write_text("First")
    (folder/"late.md").write_text("Only in the final batch · EXPECTED")
    with patch.object(project,"groups",side_effect=lambda names,state:[[n] for n in names]):
        for phrase,expected in (("EXPECTED","TESTED"),("MISSING","VIOLATION")):
            msg=Flow(h,"qa",f).command("qa Inspect phrases\nCopy from: "+str(folder)+"\nExpect: "+phrase)
            v,s=db.load("qa")
            assert v["phase"]=="decision" and len(s["measurements"])==2,msg[:550]
            assert v["proof"][0]["result"]=="pass" and v["proof"][0]["source"]["outcome"]==expected
            assert bool(v["reports"][-1]["specification"]["violations"])==(expected=="VIOLATION")
            Flow(h,"qa",f).command("stop "+v["code"])
    (folder/"size.md").write_text("x"*5729)
    manual=Flow(h,"manual",f)
    manual.command("plan Inspect this article\nCopy from: "+str(folder)+"\nFiles: size.md\nHandoffs: manual")
    view,_=db.load("manual")
    assert view["phase"]=="research"
    note="G"*1200
    manual.command("continue "+view["code"]+" "+note)
    pkt=f.packets[-1]
    assert pkt["owner_guidance_for_this_job_only"]==note and len(encode(pkt))<7900
    view,_=db.load("manual")
    manual.command("stop "+view["code"])
    print("PASS · cross-batch phrases and complete bounded steering")
if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-edge-") as root:
        os.environ["HOME"]=str(Path(root).resolve())
        main(Path.home())
