"""Real tools on disposable inputs. Never read a project or use the installed approval database."""
from pathlib import Path
import json, os, subprocess, sys, tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Fixture, Flow, Store
from frostbolt import proof_tools, qa
from frostbolt.store import Refused
from frostbolt.kit import Coordinator, COMMANDS

# Use the exact original component driver and collect its screenshot evidence.
BROWSER = """
import json,sys
from types import SimpleNamespace
from pathlib import Path
kit,root=map(Path,sys.argv[1:])
sys.path.insert(0,str(kit))
from engine import drivers
snap=SimpleNamespace(kit=kit,root=root,folder=root,driver={"entry":"component.cjs","kind":"browser","timeout":35})
response,details=drivers.invoke(snap,"demo",{"run":"actual","probes":[{"id":"press","input":"Click"}]})
assert details["browser"]["closed"] and details["browser"]["healthy"]
assert len(details["screenshots"])==1
assert response["observations"]==[{"id":"press","value":"Done"}],response
print("Playwright",details["browser"]["playwright"],"Chromium",details["browser"]["browser"])
"""
def main(base):
    os.environ["HOME"]=str(base)
    home=base/".hermes"
    home.mkdir()
    db=Store(home)
    f=Fixture()
    sid="demo"
    def run(msg):return Flow(home,sid,f).command(msg)
    def stage(msg):
        reply=run(msg)
        v=db.load(sid)[0]
        assert v and v["phase"]=="decision",reply[:900]
        return v
    root=base/"Documents"/"Synthetic QA"
    (root/"tests").mkdir(parents=True)
    script=root/"tests/proof.sh"
    script.write_text("""#!/bin/sh
set -eu
"$FROSTBOLT_LEAN" --version | /usr/bin/grep -q '4.37.1'
"$FROSTBOLT_LAKE" --version | /usr/bin/grep -qi 'lake version'
"$FROSTBOLT_Z3" -version | /usr/bin/grep -q '5.4.1'
printf '%s\\n' '{"passed":3,"failed":0,"skipped":0}'
""")
    script.chmod(0o700)
    (root/"Package.swift").write_text("// swift-tools-version:6.0\n// A read-only probe must not build this file.\n")
    assert "No candidate" in run("apple "+str(root))
    (root/"Package.swift").write_text("""// swift-tools-version:6.0
import PackageDescription
let package = Package(name: "Demo", platforms: [.macOS(.v13)], targets: [.testTarget(name: "Checks")])
""")
    entries=sorted(root.rglob("*"))
    out=run("apple "+str(root))
    assert "read-only" in out and "Package.swift" in out and sorted(root.rglob("*"))==entries,out
    assert "tests/proof.sh" in run("test-list "+str(root))
    preview=("test-setup proofs\nWorkspace: "+str(root)+"\nEntry: tests/proof.sh\nRunner: program\n"
             "Minimum: 3\nTools: lean, lake, z3\nTimeout: 45")
    for invalid in (preview.replace("program","python"),preview.replace("45","660"),preview.replace("z3","unknown"),
                    preview.replace("z3","lake"),preview+"\nCommand: whoami"):
        assert "review before enabling" not in run(invalid)
        assert not db.snapshot(sid).get("testPreview")
    out=run(preview)
    assert "review before enabling" in out and "FROSTBOLT_LAKE" in out and "FROSTBOLT_TOOL_SHA256" in out,out
    frozen=db.snapshot(sid)["testPreview"]
    spec=frozen["inputs"]["native"]
    assert spec["timeout"]==45 and spec["runner"]=="program" and spec["format"]=="counts"
    env=spec["env"]
    qa.check_tools(env)
    for wrong in [dict(FROSTBOLT_Z3="/missing"),dict(FROSTBOLT_TOOL_SHA256="a"*64),
                  dict(FROSTBOLT_TOOL_SET="lean")]:
        try:qa.check_tools({**env,**wrong})
        except Refused:pass
        else:raise AssertionError("Review failed to catch a changed tool binding.")
    authorized=run("test-enable "+frozen["id"]+" "+frozen["fingerprint"]+" Independent synthetic fixture")
    assert "registered proofs" in authorized,authorized
    job=stage("qa Confirm the proof tools start.\nWorkspace: "+str(root))
    evidence=job["reports"][-1]["features"][0]
    assert evidence["native"].get("passed")==3 and evidence["outcome"]=="UNTESTED",evidence
    run("stop "+job["code"])
    print("PASS · read-only Apple probe, reviewed script, tool binding, native Lean, Lake and Z3 in a disposable checkout")
    core=Coordinator(db.root,root,{},lambda:None)
    (root/"component.cjs").write_text("""module.exports={
load:()=>'<button onclick="this.textContent=\\'Done\\'">Click</button>',
ready:async page=>await page.locator('button').isVisible(),
observe:async(page,input)=>{await page.getByText(input).click();return page.locator('button').textContent()}}""")
    with proof_tools.command_environment(core.env,COMMANDS[2],["doctor"]) as child:
        check=subprocess.run([sys.executable,"-IBc",BROWSER,core.kit/"iceblock",root],
            env=child,text=True,capture_output=True,timeout=60,cwd=root)
        assert check.returncode==0,check.stderr[-1200:]
        print("PASS · upstream component driver and screenshot",check.stdout.strip())
        assert child["HOME"]!=core.env["HOME"]
    assert not Path(child["HOME"]).exists()
    native=core.kit/"iceblock/.venv/bin/python"
    check=subprocess.run([native,"-IBc","import hypothesis,z3; s=z3.Solver(); s.add(z3.Int('x')!=z3.Int('x')); assert s.check()==z3.unsat"],
        env=core.env,capture_output=True,timeout=20,cwd=root)
    assert check.returncode==0,check.stderr[-400:]
    print("PASS · original private Iceblock Python can use Hypothesis and a working Z3 solver")
    result=run("tools")
    assert "inconclusive" not in result.lower() and "unavailable" not in result.lower(),result
    assert all(x in result for x in ["Hypothesis","Z3","Lean","xcodebuild","xcresulttool","xctrace","lldb","playwright","Both screenshots"]),result
    print("PASS · one-chat tool inventory and original adapter checks")
    out=run("bench")
    assert "36 correct decisions" in out and "Unsupported proof claims · 0" in out,out
    metric=out.split("Frostbolt: ")[-1].split("`")[0]
    assert run(metric)==out
    wrong=metric[:-1]+("0" if metric[-1]!="0" else "1")
    try:assert "correct decisions" not in run(wrong)
    except Refused:pass
    print("PASS · benchmark, metrics replay and altered seal refused")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="frost-access-") as temp:main(Path(temp).resolve())
