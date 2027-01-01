"""Stress syntax checks on data only. Use the managed macOS Hermes Python with its pinned esbuild."""
import json
from pathlib import Path
import sys
import tempfile
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frostbolt import workspace,source_probe
from frostbolt.kit import sha,RELEASE

def check(temp,count):
    if count<64 or count%4:
        raise ValueError("Choose a multiple of four with at least 64 files.")
    if "esbuild" not in source_probe.available(["sample.ts"]):
        raise RuntimeError("This fixture needs the pinned Hermes esbuild. No editor or project code ran.")
    root=temp/"Frontend"
    for i in range(1,count+1):
        bucket=root/"src"/f"area-{(i-1)//32:07d}"
        bucket.mkdir(parents=True,exist_ok=True)
        ext,code=[
            ("ts",f"export const label{i}: string = 'Item {i}';\n"),
            ("js",f"export const id = {i};\n"),
            ("json",json.dumps({"label":"Task "+str(i)})+"\n"),
            ("css",f".task-{i} {{ color: navy }}\n"),
        ][i%4]
        last=bucket/f"module-{i:08d}.{ext}"
        last.write_text(code)
    names,media,excluded=workspace.discover(root)
    last_name=str(last.relative_to(root))
    assert len(names)==count and names[-1]==last_name and not media and not excluded
    ref=temp/"testing.md"
    marker="Item "+str(count)
    ref.write_text("Check every selected file for syntax errors and check the text "+marker+".")
    def assess(want):
        start=time.monotonic()
        stamp=workspace.fingerprint(root,names)
        report=source_probe.run(RELEASE,root,names,[marker],stamp,ref,reference_sha256=sha(ref.read_bytes()),timeout=110)
        print(count,"files",report["outcome"],report["reason"],round(time.monotonic()-start,1),"seconds",flush=True)
        assert workspace.fingerprint(root,names)==stamp and report["outcome"]==want
        coverage=report["coverage"]
        assert coverage["replays"]==2 and coverage["files"]==count and report["controls"]=="TESTED"
        assert coverage["observed"]==coverage["required"]==5
        assert all(coverage["types"][k]==count//4 for k in ["json","ts","js","css"])
        return report
    last.write_text("export const fail: string = ; // "+marker+"\n")
    bad=assess("VIOLATION")
    witness,=bad["witnesses"]
    assert witness["id"]=="ts" and witness["count"]==1 and last_name in witness["details"][0]
    last.write_text(code)
    good=assess("TESTED")
    assert bad["artifacts"]["sha256"]!=good["artifacts"]["sha256"]
    print("PASS · final file defect identified, corrected tree rechecked, all four languages accounted for")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-mixed-") as d:
        check(Path(d).resolve(),int(sys.argv[1]) if len(sys.argv)>1 else 1024)
