"""Fixed drivers and permission boundaries on synthetic arithmetic projects."""
import sys,os,tempfile,json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Flow,Fixture,Store,Refused
from frostbolt import qa_lab as lab,kit,routes
cases={
"python":{"tests/count.py":"""import json
import z3, hypothesis
print(json.dumps(dict(passed=2,failed=0,skipped=0)))"""},
"node":{"charge.test.js":"""const test = require('node:test');const assert=require('node:assert');test('ok',()=>assert.equal(4,4))"""},
"node-counts":{"tests/all.cjs":"""console.log(JSON.stringify({passed:7,failed:0,skipped:0}))"""},
"shell":{"tests/run.sh":"#!/bin/sh\nprintf '%s\\n' '{\"passed\":3,\"failed\":0,\"skipped\":0}'\n"},
"lake":{"lakefile.toml":'name = "Arithmetic"\nversion = "0.1.0"\ndefaultTargets = ["Arithmetic"]\n[[lean_lib]]\nname = "Arithmetic"\n',
"Arithmetic.lean":"theorem zero (n : Nat) : n + 0 = n := by rfl\n","lean-toolchain":"leanprover/lean4:v4.37.1\n"},
"go":{"go.mod":"module example.org/fb\n\ngo 1.24\n","math_test.go":'package calc\nimport "testing"\nfunc TestAdd(t *testing.T) { if 2+2 != 4 { t.Fatal("wrong") } }\n'},
"cargo":{"Cargo.toml":'[package]\nname="calc"\nversion="0.1.0"\nedition="2021"\n', "src/lib.rs":"#[test]\nfn test_add() { assert_eq!(2+2,4); }\n"},
"swift":{"Package.swift":'// swift-tools-version: 6.0\nimport PackageDescription\nlet package = Package(name:"TestKit",platforms: [.macOS(.v13)],targets:[.target(name:"Count"), .testTarget(name:"CountTests",dependencies:["Count"])])\n',
"Sources/Count/Add.swift":"public func plus(_ a:Int,_ b:Int)->Int{a+b}\n",
"Tests/CountTests/Add.swift":'import XCTest\nimport Count\nfinal class Check: XCTestCase { func testAdd() {XCTAssertEqual(plus(2,2),4)} }\n'}
}

def main():
    root=Path.home()
    folder=root/"Documents"/"Scratch"
    folder.mkdir(parents=True)
    home=root/".hermes"
    home.mkdir()
    core=SimpleNamespace(source=folder,kit=kit.prepare(home),env=kit.runtime_environment(home))
    v=dict(kind="qa",sourceOnly=False,whole=True,form="files")
    def find(files,view=v):return routes.discover(core,view,files)
    for kind,files in cases.items():
        tasks,gaps=find(files)
        assert len(tasks)==1 and tasks[0]["kind"]==kind,(kind,gaps,tasks)
        t=tasks[0]
        if kind=="swift":
            assert t["host"]
            continue
        assert not t["host"]
        r=lab.run(core,t,files,{},lambda:False)
        assert r["status"]==("BUILT" if kind=="lake" else "TESTED"),(kind,r)
        assert not gaps
        print("PASS · selected",kind,r["status"])
    unsupported={
        "project.pbxproj":"placeholder", "some.test.js":"test('x',()=>1)",
        "package.json":json.dumps({"scripts":{"test":"echo succeeded && exit 0"}}),
        "requirements.txt":"-r /outside/file", "test_other.py":"def test_one(): pass",
        "Cargo.toml":"[package]\nname='small'\n", "Package.swift":".package(url: example).testTarget()",
        "Tests/Spec.swift":"import Foundation\n", "pom.xml":"<project/>", "main.py":"print(123)",
        "lakefile.toml":'name="Some"\n', "lean-toolchain":"other"}
    tasks,gaps=find(unsupported)
    assert not tasks and len(gaps)>=5,(tasks,gaps)
    assert not find(cases["node"],dict(v,sourceOnly=True))[0]
    assert not find(cases["node"],dict(v,whole=False))[0]
    assert not find(cases["node"],dict(v,iceSkipped=[{"reason":"stale"}]))[0]
    assert not find(cases["node"],dict(v,features=["bound"],protected=["charge.test.js"]))[0]
    assert not find(cases["node"],dict(v,kind="plan"))[0]
    with patch.object(lab,"runtime",side_effect=Refused("tampered")):
        assert not find(cases["node"])[0] and find(cases["node"])[1]
    for n in ["testCosts.py","check/test.py","x.test.ts","tests/demo.rs","app/Package.swift","scripts/check.sh","go.mod","src/ThingTests.swift"]:
        assert routes.protected(n),n
    fixture={"My.xcodeproj/project.pbxproj":"// placeholder",
        "My.xcodeproj/xcshareddata/xcschemes/My.xcscheme":'<Scheme><TestAction><Testables><TestableReference skipped="NO"/></Testables></TestAction></Scheme>'}
    tasks,gaps=find(fixture)
    assert not gaps and [t["kind"] for t in tasks]==["xcode"] and tasks[0]["host"],(tasks,gaps)
    assert not find({"a.swift":"import Foundation\n"})[0]
    assert not find({**fixture,"My.xcodeproj/xcshareddata/xcschemes/My.xcscheme":"<!DOCTYPE bogus><Scheme/>"})[0]
    print("PASS · unsupported manifests, custom npm scripts, stale and duplicate approvals produce no automatic execution")
    shell=dict(minimum=1,kind="shell")
    for bad in [dict(passed=True,failed=0,skipped=0),dict(passed=0,failed=0,skipped=0),
                 dict(passed=1,failed=0,skipped=1),dict(passed=9999999999,failed=0,skipped=0)]:
        assert lab.outcome(shell,0,bad,"","")["status"]=="INCONCLUSIVE"
    assert not lab.counts("python",0,'{"passed":1,"other":0}',"",None)
    assert not lab.counts("node",0,'# tests 1\n# pass 1\n',"",None)
    assert lab.outcome(shell,1,dict(passed=1,failed=0,skipped=0),"","")["status"]=="INCONCLUSIVE"
    items={**cases["swift"],**cases["node"]}
    for name,body in items.items():
        full=folder/name
        full.parent.mkdir(parents=True,exist_ok=True)
        full.write_text(body)
    db=Store(home)
    fake=Fixture()
    def chat(msg,phase):
        out=Flow(home,"mac",fake).command(msg)
        a,s=db.load("mac")
        assert a and a["phase"]==phase,(msg,a and a["phase"],out[:950])
        return a,out
    with patch.object(lab,"run",side_effect=AssertionError("executed without consent")) as attempts:
        a,out=chat("qa "+str(folder),"setup")
        assert not a["setupRequest"]["host"] and a["choices"]==["allow","skip","stop"]
        a,out=chat("allow "+a["code"],"setup")
        assert not attempts.called and a["setupRequest"]["host"] and "outside the sandbox" in out
        assert a["choices"]==["allow-host","skip","stop"]
        b,out=chat("allow "+a["code"],"setup")
        assert b["code"]==a["code"] and "paused" in out and not attempts.called
    a,out=chat("allow-host "+a["code"],"decision")
    checks=a["reports"][-1]["projectChecks"]
    assert len(checks)==2 and all(x["status"]=="TESTED" for x in checks),checks
    assert len({x["approval"] for x in checks})==2
    chat("stop "+a["code"],"closed")
    print("PASS · distinct host approval before a real SwiftPM XCTest and sandboxed Node check")
if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-drivers-") as d:
        os.environ["HOME"]=str(Path(d).resolve())
        main()
