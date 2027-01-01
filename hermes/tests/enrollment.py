"""Exercise explicit owner enrollment with synthetic code in a private home, including real Iceblock receipts."""
from pathlib import Path
import os,sys,tempfile,json,shutil
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Fixture,Flow,Store
from frostbolt.kit import sha

def main(home):
    h=home/".hermes";h.mkdir()
    db=Store(h)
    root=home/"Documents"/"Reading list"
    (root/"tests").mkdir(parents=True)
    assert root.resolve()==root and root.is_relative_to(home)
    py=root/"tests/test_labels.py"
    code=("import unittest,json\nfrom pathlib import Path\nclass Label(unittest.TestCase):\n"
          "    def test_label(self):\n        self.assertEqual(json.loads(Path('card.json').read_text())['title'], 'Add book')\n"
          "    def test_rule(self):\n        self.assertTrue(Path('RULE.md').is_file())\n"
          "if __name__=='__main__': unittest.main()\n")
    data=root/"card.json"
    data.write_text('{"title":"Borrow"}')
    py.write_text(code)
    (root/"RULE.md").write_text("Use Add book for this action.")
    f=Fixture()
    def run(msg,sid="owner",stage=None):
        flow=Flow(h,sid,f)
        reply=flow.command(msg)
        if stage:
            view=db.load(sid)[0]
            assert view and view["phase"]==stage,(reply[:800],view and view.get("attention"))
            return view
        return reply
    def peek():
        return db.snapshot("owner").get("testPreview")
    preview="test-setup books\nWorkspace: "+str(root)+"\nEntry: tests/test_labels.py\nMinimum: 2\nProtect: RULE.md"
    path=db.root/"kit/iceblock/procedures"/sha(os.fsencode(root))/"books"
    assert "tests/test_labels.py" in run("test-list "+str(root))
    assert "review before enabling" in run(preview)
    draft=peek()
    assert len(draft["inputs"]["files"])==2 and not path.exists()
    assert db.snapshot("other").get("testPreview") is None
    confirm="test-enable "+draft["id"]+" "+draft["fingerprint"]+" Disposable fixture review"
    assert "original chat" in run(confirm,"other")
    assert "original chat" in run(confirm.replace(draft["fingerprint"],"0"*64))
    py.write_text(code+"# Modified\n")
    assert "changed" in run(confirm) and not path.exists()
    py.write_text(code)
    assert "discarded" in run("test-discard "+draft["id"])
    assert not peek() and "original chat" in run(confirm)
    assert "review before enabling" in run(preview)
    draft=peek()
    confirm="test-enable "+draft["id"]+" "+draft["fingerprint"]+" Disposable fixture review"
    assert "reviewer" in run(confirm.replace("Disposable fixture review","Frostbolt"))
    old=root.with_name("Backup")
    def swap():
        root.rename(old)
        shutil.copytree(old,root)
    def restore(label):
        root.rename(root.with_name(label))
        old.rename(root)
    swap()
    assert "changed" in run(confirm) and not path.exists()
    restore("Other")
    approved=run(confirm)
    assert "registered books" in approved,approved[:480]
    assert not peek() and (path/"current.json").exists()
    assert "original chat" in run(confirm)
    assert "already" in run(preview)
    print("PASS · actual Iceblock inspect and pin, stale preview, digest and chat binding, replay, no overwrite")
    f.answers.update(research=dict(plan="Change only the title on the card.",markers=["Add book"],targets=["card.json"]),
        build=dict(files={"card.json":'{"title":"Add book"}'}))
    v=run("start Change the label.\nWorkspace: "+str(root)+"\nExpect: Add book",stage="approval")
    assert v["features"][0]["native"] and not v["features"][0]["checked"]
    assert set(v["protected"])=={"RULE.md","tests/test_labels.py"}
    assert "open project" in run(preview.replace("setup books","setup alternate"),"other")
    v=run("approve "+v["code"],stage="decision")
    baseline=v["proof"][0]["features"][0]
    last=v["reports"][-1]["features"][0]
    print("Native results",baseline.get("native"),last.get("native"),flush=True)
    assert baseline["native"]["outcome"]=="INCONCLUSIVE",baseline
    assert last["native"]["passed"]==2 and last["outcome"]=="UNTESTED"
    assert v["result"]["overall"]!="clean" and "accept-gaps" in v["choices"]
    v=run("retest "+v["code"],stage="decision")
    assert v["reports"][-1]["features"][0]["run"]!=last["run"]
    run("stop "+v["code"],stage="closed")
    msg="qa Check the label\nWorkspace: "+str(root)
    swap()
    v=run(msg,stage="decision")
    assert not v["features"] and v["iceSkipped"] and not v["reports"][-1]["features"]
    run("stop "+v["code"],stage="closed")
    restore("Copy")
    alias=root.with_name("reading list")
    if alias.exists() and alias.samefile(root):
        assert "spelling" in run(msg.replace(str(root),str(alias)))
        (root/"tests").rename(root/"Tests")
        v=run(msg,stage="decision")
        assert "Tests/test_labels.py" in v["protected"]
        run("stop "+v["code"],stage="closed")
        (root/"Tests").rename(root/"tests")
    v=run(msg+"\nTesting: source",stage="decision")
    assert not v["features"] and v["sourceOnly"] and not v["reports"][-1]["features"]
    run("stop "+v["code"],stage="closed")
    v=run(msg+"\nFeature: books",stage="decision")
    assert v["features"][0]["id"]=="books" and v["reports"][-1]["features"][0]["native"]["passed"]==2
    run("stop "+v["code"],stage="closed")
    py.write_text(code+"# Changed\n")
    v=run(msg,stage="decision")
    assert not v["features"] and v["iceSkipped"]
    run("stop "+v["code"],stage="closed")
    assert "stale Iceblock" in run("start Change the label.\nWorkspace: "+str(root))
    print("PASS · native-only automatic baseline, QA and retest, protected tests, source only, stale refusal, no invented feature pass")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-enroll-") as tmp:
        os.environ["HOME"]=str(Path(tmp).resolve())
        main(Path.home())
