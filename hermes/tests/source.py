"""Exercise positive and faulty controls against the packaged Iceblock finite engine."""
import os,sys,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frostbolt import source_probe as src,project
from frostbolt.kit import sha,RELEASE

def main(home):
    root=home/"Test"
    root.mkdir()
    ref=home/"rule.md"
    ref.write_text("The public text must include a catalog. Script strings cannot count.")
    good={"empty/__init__.py":"","main.py":"pass","x.json":'{"label":1}',"x.toml":"x = 1","index.html":
        "<html><title>Shelf</title><body><p>Catalog</p><style>a{color:blue}</style><script>const x = 1</script></body></html>",
        "c.swift":"let value = 1","app.js":"alert('never run')","x.ts":"let n:number=5","widget.tsx":"const el = <p/>",
        "view.jsx":"const x = <span />","styles.css":"body{}","test.xml":"<an/>","x.plist":
        '<?xml version="1.0"?><plist version="1.0"><false/></plist>',"x.jsonl":'{"n":1}\n{"n":2}'}
    bad={"main.py":"def :","x.json":'{"n":1,"n":2}',"x.toml":"a = [","app.js":"var v = (","c.swift":"let v = (",
            "x.ts":"var y = ;","widget.tsx":"const x = (","view.jsx":"<","styles.css":"a {","test.xml":"<xx>","x.plist":"<a>",
            "x.jsonl":"{} \n {","index.html":"<html><title>Example</title><body>Text<script>const x = ; // Catalog</script></body></html>"}
    def run(files,expected,change=False):
        for n,t in files.items():
            (root/n).parent.mkdir(parents=True,exist_ok=True)
            (root/n).write_text(t)
        if change:(root/"main.py").write_text("stale")
        r=src.run(RELEASE,root,list(files),["Catalog"],project.digests(files),ref,closed_world=True,
            reference_sha256=sha(ref.read_bytes()))
        print(r.get("outcome"),r.get("reason"),[p["id"] for p in r.get("probes",[])])
        assert r["outcome"]==expected,r
        if expected!="INCONCLUSIVE":
            assert r["controls"]=="TESTED" and r["coverage"]["replays"]==2
            assert len(r["attempts"]["good"])==2 and len(r["attempts"]["faulty"])==2
        return r
    arms=src.available(good)
    healthy=run(good,"TESTED")
    broken=run({**good,**bad},"VIOLATION")
    want={"json","toml","py","text-1","xml","plist","jsonl"}
    if "esbuild" in arms:want.update({"inline","css","ts","tsx","js","jsx"})
    if "swift" in arms:want.add("swift")
    actual={w["id"] for w in broken["witnesses"]}
    assert want<=actual,(want-actual,broken)
    run(good,"INCONCLUSIVE",True)
    scripts={"bin/show":"#!/usr/bin/env -S python3 -IB\nraise RuntimeError('Catalog')\n",
        "tools/read":"#!/usr/bin/env node\nthrow new Error('never run');\n"}
    checks=run(scripts,"TESTED")
    assert checks["coverage"]["types"].get("py")==checks["coverage"]["types"].get("js")==1
    wrong=run({"bin/show":"#!/usr/bin/python3\ndef ( #Catalog\n","tools/read":"#!/usr/bin/env node\nconst x = ;"},"VIOLATION")
    assert "py" in {row["id"] for row in wrong["witnesses"]}
    print("PASS · extensionless Python and Node entry points checked without execution")
    if "esbuild" in arms:
        many={f"components/item-{i:02d}.ts":f"export const item: string = 'Catalog {i}'" for i in range(48)}
        run(many,"TESTED")
        for i in (1,3,18,27,44,47):
            many[f"components/item-{i:02d}.ts"]="export const item: string = ;"
        faults=run(many,"VIOLATION")
        witness=next(w for w in faults["witnesses"] if w["id"]=="ts")
        assert witness["count"]==6 and len(witness["details"])==4
        assert all(f"item-{i:02d}.ts" in msg for i,msg in zip((1,3,18,27),witness["details"]))
        print("PASS · bounded parser workers, all failures counted, stable project order over both reads")
    old=sha(ref.read_bytes())
    ref.write_text("Different rule")
    assert src.run(RELEASE,root,list(good),[],project.digests(good),ref,reference_sha256=old)["outcome"]=="INCONCLUSIVE"
    print("PASS ·",len(healthy["probes"]),"calibrated source probes across",len(good),"files, failures reproduced and stale inputs held")
if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="source-test-") as d:main(Path(d).resolve())
