"""Run only the pinned practice app in a disposable kit. No owner project registration."""
import os,sys,tempfile,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Flow,Store,Fixture
from frostbolt.kit import sha

def main(home):
    h=home/".hermes";h.mkdir()
    root=home/"Documents"/"Practice Library"
    source=Path(__file__).resolve().parents[1]/"guide"/"practice-library"
    assert home.name.startswith("fb-practice-") and not root.exists() and source.resolve()==source
    shutil.copytree(source,root,symlinks=True)
    for name,digest in (("tests/test_books.cjs","79668db83672279528c476084a7deb524d261e3dd0d885996f5a43fd6db41540"),
                        ("src/library.js","42e44e0786695c9880f231dde9cc880c2038ebf3ee7b9bca219fa989ffd54ceb")):
        file=root/name
        if file.resolve()!=file or sha(file.read_bytes())!=digest:raise RuntimeError("Unexpected practice app")
    db=Store(h)
    f=Fixture()
    def run(msg):
        return Flow(h,"example",f).command(msg)
    def qa():
        reply=run("qa Check the reading list\nWorkspace: "+str(root)+"\nExpect: Add book")
        v=db.load("example")[0]
        assert v and v["phase"]=="decision" and len(v["files"])==10,reply[:580]
        assert v["proof"][-1]["source"]["outcome"]=="TESTED"
        assert set(v["protected"])=={"tests/test_books.cjs","docs/requirements.md"}
        r=v["reports"][-1]["features"][0]
        assert r["outcome"]!="TESTED" and "accept" not in v["choices"]
        run("stop "+v["code"])
        return r["native"]
    assert "test_books.cjs" in run("test-list "+str(root))
    output=run("test-setup book-labels\nWorkspace: "+str(root)+"\nEntry: tests/test_books.cjs\nMinimum: 6\nProtect: docs/requirements.md")
    p=db.snapshot("example").get("testPreview")
    assert p and p["inputs"]["native"]["format"]=="counts",output
    message=run("test-enable "+p["id"]+" "+p["fingerprint"]+" Pinned synthetic example")
    assert "registered book-labels" in message,message
    ok=qa()
    assert ok["passed"]==6 and ok["skipped"]==0,ok
    app=root/"src/library.js"
    app.write_text(app.read_text().replace("b.id === id","b.id === 1"))
    bad=qa()
    assert bad["outcome"]=="INCONCLUSIVE",bad
    print("PASS · 10-file example, actual Node suite, six passing cases, wrong-copy defect caught despite syntax pass")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-practice-") as tmp:
        os.environ["HOME"]=str(Path(tmp).resolve())
        main(Path.home())
