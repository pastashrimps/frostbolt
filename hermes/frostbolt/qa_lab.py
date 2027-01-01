"""Fixed project test drivers. Only setup_flow may admit a test to a disposable work tree."""
from __future__ import annotations
import hashlib
import csv
import tarfile
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile
from . import proof_tools as tools, workspace
from .kit import BASE, sha, wheel_record
from .store import Refused, checkfile, encode, require

PYTHON = tools.HERMES / "tools/python-3.14.9+20261021-darwin-arm64/bin/python3.14"
PYTEST = BASE / "qa-pytest.zip"
PYHASH = "51504e3c551bf50ebff1f4d88aa68ec1a1cb8c742f9b8bd3baccd6c3991141b7"
TESTHASH = "499dcef5e3565dc4354df4db698ed51840460083a70ed8bfc8475ef39c7ed1dd"
GO = Path("/opt/homebrew/Cellar/go/1.27.4/libexec/bin/go")
CARGO = Path("/opt/homebrew/Cellar/rust/1.100.0/bin/cargo")
RUST = CARGO.with_name("rustc")
PINS = {
    GO:"05f88ad8cc1e19f455104bd936e255e9ac9acf7b7725df96fb59e7260b425252",
    CARGO:"a0b2b21cbf92c232909503e348700c161c08a8f719436149e6f695f06f6f2f2c",
    RUST:"a73c15a0924708c474512b95e3f4f3eb53d4c13c32ac281868e546295fac7c68",
}
APPLE = {"swift", "xcode"}
SHELLS = {".sh":"/bin/sh", ".zsh":"/bin/zsh", ".bash":"/bin/bash"}
NODE_TOOLS = {"vitest":"node_modules/vitest/vitest.mjs", "jest":"node_modules/jest/bin/jest.js",
              "mocha":"node_modules/mocha/bin/mocha.js"}
TIMEOUT = {"swift":180, "xcode":240, "go":120, "cargo":120, "lake":90}
MAX_LOG = 1024 * 1024

def check(path, digest=None):
    require(path.resolve(strict=True)==path and path.is_file(),"Local verification tool missing.")
    actual=tools.filehash(path)
    require(not digest or actual==digest,"The installed verification tool changed.")
    return {"path":str(path),"sha256":actual}

def runtime(core, kind, extra=()):
    """Resolve through the kit alone. Never execute a project command to discover dependencies."""
    data={}
    if kind not in APPLE:
        data["sandbox"]=check(Path("/usr/bin/sandbox-exec"))
    if kind in ("pytest","python"):
        kit=core.kit
        env=kit/"iceblock/.venv"
        stamp=sha(encode(dict(sorted(wheel_record(env).items()))).encode())
        require(env.resolve()==env and stamp==checkfile(kit/".wheels").read_text(),
                "The private verification environment changed.")
        data["Python"]=check(PYTHON,PYHASH)
        data["pytest"]=check(PYTEST,TESTHASH)
        data["private"]=stamp
    if kind in ("node","node-counts",*NODE_TOOLS):
        data.update(tools.native_paths(["node"]))
    if kind=="shell":
        for ext,path in SHELLS.items():data[ext]=check(Path(path))
    if kind=="go":data["go"]=check(GO,PINS[GO])
    if kind=="cargo":data.update(cargo=check(CARGO,PINS[CARGO]),rustc=check(RUST,PINS[RUST]))
    if kind=="lake":data.update(tools.native_paths(["lean","lake"]))
    if kind=="swift":data.update(tools.native_paths(["swift","swift-test"]))
    if kind=="xcode":data.update(tools.native_paths(["xcodebuild","xcresulttool"]))
    if extra:data.update(tools.native_paths(extra))
    require(len(data)>int(kind not in APPLE),"Unsupported local verification tool.")
    return data

# File contents, environment variables and command lines from project configuration
# cannot extend this policy. The temporary work tree is never the original checkout.
# macOS compiler front ends need additional service access; only explicitly approved
# trusted Apple builds use the separate host path below.
SANDBOX = r"""(version 1)
(deny default (with no-log))
(allow file-read-metadata sysctl-read)
(allow file-read* (literal "/") (literal "/etc/localtime") (literal (param "EXE")) (subpath "/System") (subpath "/usr/lib") (subpath "/usr/share")
   (subpath "/private/var/db/timezone") (literal "/private/etc/localtime")
   (literal "/private/etc/ssl/openssl.cnf") (literal "/dev/null") (literal "/dev/random") (literal "/dev/urandom"))
(allow file-write* (literal "/dev/null") (subpath (param "TMP")))
(allow file-read* (subpath (param "TMP")))
(allow mach-lookup (global-name "com.apple.system.logger") (global-name "com.apple.system.notification_center"))
(allow process-exec (literal (param "EXE")))
"""

def cage(command,task,tools_seen,base):
    """Permit reads from a small list of installed runtimes. No personal folders, network or fallback."""
    kind=task["kind"]
    if kind in APPLE:return command
    reads=[]
    executables=[]
    rules=SANDBOX
    if kind in ("pytest","python"):
        reads+=[PYTHON.parents[1],Path("/opt/homebrew/Cellar/z3/5.4.1")]
    if kind in ("node","node-counts",*NODE_TOOLS):
        reads.append(tools.NODE.parents[1])
    if kind=="lake":
        reads.append(tools.LEANROOT)
        executables.extend([tools.LEANROOT/"bin"])
    if kind in ("go","cargo","shell","vitest","jest","mocha","lake"):
        rules+="\n(allow process-fork)\n"
    if kind in ("vitest","jest","mocha"):
        rules+="(allow ipc-posix-shm)\n"
    if kind in ("cargo","go"):
        compiler=GO.parents[1] if kind=="go" else CARGO.parents[1]
        reads.extend([compiler, Path("/Applications/Xcode.app/Contents/Developer"),Path("/opt/homebrew/Cellar/llvm/23.1.6")])
        executables.extend([compiler,base/"tmp",base/"target"])
        if kind=="cargo":
            executables.extend([Path("/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin")])
            reads.extend([Path("/opt/homebrew/Cellar/libgit2"),Path("/opt/homebrew/Cellar/libssh2"),
                          Path("/opt/homebrew/Cellar/openssl@4"),Path("/opt/homebrew/Cellar/zstd"),
                          Path("/opt/homebrew/Cellar/sqlite"),Path("/opt/homebrew/Cellar/z3"),
                          Path("/opt/homebrew/Cellar/llhttp")])
    if kind=="shell":
        reads.extend([Path("/bin"),Path("/usr/bin")])
        executables.append(Path("/bin/bash"))
        for name in ("test","cat","echo","printf","basename","dirname","grep","awk","wc","tr","sed","cut","sort","cmp","diff"):
            for path in (Path("/usr/bin")/name,Path("/bin")/name):
                if path.is_file():executables.append(path)
    for key in task.get("extra",[]):
        if key in ("lean","lake"):reads.append(tools.LEANROOT)
        if key=="z3":reads.append(Path("/opt/homebrew/Cellar/z3/5.4.1"))
        if key=="node":reads.append(tools.NODE.parents[1])
        if key in ("lean","z3","node","lake"):
            rules+="(allow process-fork)\n"
            executables.append(Path(tools_seen[key]["path"]))
    args=["/usr/bin/sandbox-exec","-D","TMP="+str(base),"-D","EXE="+str(Path(command[0]).resolve(strict=True))]
    for i,path in enumerate(dict.fromkeys(reads+executables)):
        name="R"+str(i)
        args.extend(["-D",name+"="+str(path)])
        if path in executables:
            rules+='(allow process-exec (subpath (param "'+name+'")))\n'
        rules+='(allow file-read* (subpath (param "'+name+'")))\n'
    return [*args,"-p",rules,*command]

def environment(base):
    for sub in ("tmp","home","target","tools","deps"):
        (base/sub).mkdir(mode=0o700)
    return dict(PATH="/usr/bin:/bin",HOME=str(base/"home"),TMPDIR=str(base/"tmp"),
        LANG="en_US.UTF-8",LC_ALL="en_US.UTF-8",TZ="UTC",CI="true",TERM="dumb",NO_COLOR="1",
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",PYTHONDONTWRITEBYTECODE="1",
        HYPOTHESIS_STORAGE_DIRECTORY=str(base/"tmp/hypothesis"),GIT_CONFIG_GLOBAL="/dev/null",
        GIT_CONFIG_NOSYSTEM="1",GIT_TERMINAL_PROMPT="0",XDG_CACHE_HOME=str(base/"home"))

PY_RUN = """import sys,runpy,os
tools,env,where=sys.argv[1:4]
sys.path.extend([tools,env,os.path.join(os.path.dirname(tools),'deps')])
sys.path.extend([where,os.path.join(where,"src")])
sys.argv=sys.argv[4:]
if sys.argv[0]=="pytest":
    import pytest
    raise SystemExit(pytest.main(sys.argv[1:]))
runpy.run_path(sys.argv[0],run_name="__main__")
"""

def invocation(task, tools_seen, env, cwd, base):
    kind=task["kind"]
    entries=task["entries"]
    path=lambda key:tools_seen[key]["path"]
    for n in task.get("extra",[]):
        env["FROSTBOLT_"+n.upper().replace("-","_")]=path(n)
    if task.get("extra"):env["PATH"]=os.pathsep.join([*(str(Path(path(n)).parent) for n in task["extra"]),env["PATH"]])
    if kind in ("pytest","python"):
        if kind=="pytest":
            args=["pytest","-q","--tb=short","-p","no:cacheprovider","--import-mode=importlib",
                "-c",str(base/"tools/pytest.ini"),"--rootdir",str(cwd),"--junitxml",str(base/"tests.xml"),"--",*entries]
        else:args=[str(cwd/entries[0])]
        return [path("Python"),"-IBS","-c",PY_RUN,str(base/"tools"),str(base/"lib"),str(cwd),*args]
    if kind=="node":
        return [path("node"),"--test","--test-isolation=none","--test-reporter=tap","--",*entries]
    if kind=="node-counts":return [path("node"),"--",str(cwd/entries[0])]
    if kind in NODE_TOOLS:
        args={"vitest":["run","--reporter=json","--no-file-parallelism","--maxWorkers=1"],
              "jest":["--runInBand","--json","--no-cache"],"mocha":["--reporter","json"]}[kind]
        return [path("node"),NODE_TOOLS[kind],*args]
    if kind=="shell":return [SHELLS[Path(entries[0]).suffix],str(cwd/entries[0])]
    if kind=="lake":
        env.update(LEAN_SYSROOT=str(tools.LEANROOT),PATH=str(tools.LEANROOT/"bin")+":/usr/bin:/bin")
        return [path("lake"),"build"]
    if kind=="go":
        env.update(GOPROXY="off",GOSUMDB="off",GOWORK="off",GOTOOLCHAIN="local",GOENV="off",CGO_ENABLED="0",
                   GOROOT=str(GO.parents[1]),GOCACHE=str(base/"tmp/go"),GOMODCACHE=str(base/"tmp/mod"))
        return [path("go"),"test","-json","-mod=readonly","-count=1","-p=2","./..."]
    if kind=="cargo":
        env.update(SDKROOT="/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk",
                   CARGO_HOME=str(base/"home"),CARGO_NET_OFFLINE="true",CARGO_TARGET_DIR=str(base/"target"),
                   RUSTC=path("rustc"),RUSTDOC=str(RUST.with_name("rustdoc")),
                   PATH=str(CARGO.parent)+":/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin:/usr/bin:/bin")
        return [path("cargo"),"test","--offline","-j","2","--lib","--tests","--","--test-threads=1"]
    if kind=="swift":
        return [path("swift-test"),"--disable-automatic-resolution","--scratch-path",str(base/"target"),
                "--xunit-output",str(base/"tests.xml"),"--jobs","2"]
    if kind=="xcode":
        return [path("xcodebuild"),"test","-workspace" if entries[0].endswith(".xcworkspace") else "-project",
            entries[0],"-scheme",entries[1],"-destination","platform=macOS","-derivedDataPath",str(base/"target"),
            "-resultBundlePath",str(base/"tests.xcresult"),"-disableAutomaticPackageResolution",
            "-skipPackageUpdates","-jobs","2","CODE_SIGNING_ALLOWED=NO"]
    raise Refused("Unknown project test driver.")

def process(command,cwd,env,log,seconds,stop):
    # Files live outside the sandbox. Streaming a large log must never fill the parent.
    start=time.monotonic()
    with (log/"stdout").open("xb") as out,(log/"stderr").open("xb") as err:
        proc=subprocess.Popen(command,cwd=cwd,env=env,stdout=out,stderr=err,stdin=subprocess.DEVNULL,
                              start_new_session=True,close_fds=True)
        try:
            while proc.poll() is None:
                if stop():raise Refused("Stopped before finishing project tests.")
                if time.monotonic()-start>seconds or out.tell()+err.tell()>8*MAX_LOG:
                    raise TimeoutError
                try:proc.wait(timeout=.15)
                except subprocess.TimeoutExpired:pass
        finally:
            # Also close subprocesses left behind by a test on ordinary completion.
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            proc.wait(timeout=6)
    data=[]
    for name in ("stdout","stderr"):
        f=checkfile(log/name)
        with f.open("rb") as stream:
            stream.seek(max(0,f.stat().st_size-MAX_LOG))
            data.append(stream.read(MAX_LOG).decode("utf-8","replace"))
    return proc.returncode,*data

def xml_counts(file):
    require(file.resolve()==file and checkfile(file).is_file() and 0<file.stat().st_size<=8*MAX_LOG,"The suite produced no usable test report.")
    raw=file.read_bytes()
    require(b"<!DOCTYPE" not in raw.upper() and b"<!ENTITY" not in raw.upper(),"Unexpected test report.")
    root=ET.fromstring(raw)
    cases=list(root.iter("testcase"))
    failures=[c for c in cases if c.find("failure") is not None]
    errors=sum(1 for c in cases if c.find("error") is not None)
    skipped=sum(1 for c in cases if c.find("skipped") is not None)
    failed=len(failures)
    ids=[(e.get("classname","")+"."+e.get("name",""))[:200] for e in cases]
    hint=ids[cases.index(failures[0])] if failures else ""
    if failures:
        hint+=" "+failures[0].find("failure").get("message","")[:200]
    return dict(passed=len(cases)-skipped-failed-errors,failed=failed,errors=errors,skipped=skipped,
                names=sha(encode(sorted(ids)).encode()),hint=hint)

def counts(kind,rc,out,err,base):
    if kind=="pytest":return xml_counts(base/"tests.xml")
    if kind=="swift":
        # SwiftPM can send only Swift Testing to xUnit and XCTest to stdout.
        # Count the final XCTest summary separately. Never double-count xUnit.
        text=out+"\n"+err
        suites=re.findall(r"Executed (\d+) tests?, (?:with (\d+) tests? skipped and )?with (\d+) failures?",text)
        native=re.findall(r"Test run with (\d+) tests? (?:in \d+ suites? )?(passed|failed)",text)
        a,b,c=(int(x or 0) for x in (suites[-1] if suites else ("","","")))
        m=int(native[-1][0]) if native else 0
        if m:
            try:r=xml_counts(base/"tests.xml")
            except (Refused,ET.ParseError):return {}
            if sum(r[k] for k in ("passed","failed","skipped","errors"))!=m:return {}
        else:r=dict(passed=0,failed=0,skipped=0)
        if a:
            r["passed"]+=a-b-c
            r["failed"]+=c
            r["skipped"]+=b
        return r
    if kind=="lake":
        if rc==0 and re.search(r"Build completed successfully \([1-9][0-9]* jobs?\)",out+err):
            return dict(build=True)
        return {}
    if kind=="node":
        summary=dict(re.findall(r"^# (tests|pass|fail|cancelled|skipped|todo) ([0-9]+)\s*$",out,re.M))
        if set(summary)!={"tests","pass","fail","cancelled","skipped","todo"}:return {}
        n={k:int(v) for k,v in summary.items()}
        if n["tests"]!=sum(v for k,v in n.items() if k!="tests"):return {}
        return dict(passed=n["pass"],failed=n["fail"],errors=n["cancelled"],skipped=n["skipped"]+n["todo"],
                    hint=next(iter(re.findall(r"^not ok [0-9]+ - (.*)$",out,re.M)),""))
    if kind=="go":
        events=[json.loads(line) for line in out.splitlines() if line.startswith("{")]
        observed=[e["Action"] for e in events if e.get("Test") and "/" not in e["Test"]]
        return dict(passed=observed.count("pass"),failed=observed.count("fail"),skipped=observed.count("skip"))
    if kind=="cargo":
        totals=re.findall(r"test result: (?:ok|FAILED)\. (\d+) passed; (\d+) failed; (\d+) ignored;",out)
        if not totals:return {}
        a,b,c=map(sum,zip(*(map(int,t) for t in totals)))
        return dict(passed=a,failed=b,skipped=c)
    if kind in ("vitest","jest"):
        parsed=json.loads(out)
        if not isinstance(parsed,dict) or parsed.get("numRuntimeErrorTestSuites"):return {}
        return dict(passed=parsed["numPassedTests"],failed=parsed["numFailedTests"],
                    skipped=parsed.get("numPendingTests",0)+parsed.get("numTodoTests",0))
    if kind=="mocha":
        data=json.loads(out)["stats"]
        return dict(passed=data["passes"],failed=data["failures"],skipped=data["pending"])
    if kind in ("shell","python","node-counts"):
        value=json.loads(out)
        if type(value) is dict and set(value)=={"passed","skipped","failed"} and not err.strip():return value
    return {}

def reason(out,err):
    text=out+"\n"+err
    if "ModuleNotFoundError:" in text or "ERR_MODULE_NOT_FOUND" in text or "MODULE_NOT_FOUND" in text:
        return "An import is missing from the temporary environment."
    if any(m in text for m in ("Operation not permitted","Permission denied","Sandbox:","sandbox_apply")):
        return "A required capability is outside the approved test environment."
    if "no tests ran" in text or "0 tests" in text or "No tests found" in text:
        return "No tests were collected."
    if "error:" in text:return "The tool reported a build, import or setup error."
    return "The runner did not return a complete passing report."

def outcome(task,rc,result,out,err):
    if result=={"build":True} and task["kind"]=="lake" and rc==0:
        return dict(status="BUILT",reason="Lake built the package. This alone proves no theorem.")
    a,b,c,d=(result.get(k,0) for k in ("passed","failed","skipped","errors"))
    if not all(type(v) is int and 0<=v<=10_000_000 for v in (a,b,c,d)) or a+b+c+d==0:
        return dict(status="INCONCLUSIVE",reason=reason(out,err))
    data=dict(passed=a,failed=b,skipped=c,errors=d)
    if result.get("names"):data["names"]=result["names"]
    expected=task["minimum"]
    if b and not d and rc in (1,65,101) and not any(m in out+err for m in
            ("MODULE_NOT_FOUND","ModuleNotFoundError","ERR_MODULE_NOT_FOUND","SyntaxError:","Operation not permitted")):
        hint=" ".join(str(result.get("hint","")).split())[:240]
        if not hint.isprintable() or workspace.SENSITIVE.search(hint.encode()):hint=""
        return dict(**data,status="FAILED",reason="The project runner reported failing tests.",finding=hint)
    if rc or b or d:return dict(**data,status="INCONCLUSIVE",reason=reason(out,err))
    if c or a<expected:return dict(**data,status="INCONCLUSIVE",reason="Skipped or missing tests. Expected at least "+str(expected)+" passes without skips.")
    return dict(**data,status="TESTED",reason="The project suite passed on a disposable copy.")

def copy_index(source,dest,lookup,media):
    for name in lookup:
        p=dest/name
        p.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        with p.open("xb") as f:f.write(lookup[name].encode())
    for name,digest in media.items():
        p=dest/name
        p.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        data=workspace.raw(source,name,asset=True)
        require(sha(data)==digest,"A media input changed.")
        with p.open("xb") as f:f.write(data)

def run(core,task,lookup,media,stop,deps=None,*,debug=None):
    kind=task["kind"]
    try:
        seen=runtime(core,kind,task["extra"])
        require(seen==task["runtime"],"The approved verification tools changed.")
        with tempfile.TemporaryDirectory(prefix="fb-audit-",dir=core.env["TMPDIR"]) as temp:
            folder=Path(temp).resolve()
            base=folder/"run"
            base.mkdir(mode=0o700)
            env=environment(base)
            source=base/"source"
            source.mkdir(mode=0o700)
            copy_index(core.source,source,lookup,media)
            cwd=source/task["root"]
            require(cwd.resolve()==cwd and cwd.is_relative_to(source),"Unexpected package root.")
            if kind in ("python","pytest"):
                with zipfile.ZipFile(PYTEST) as z:z.extractall(base/"tools")
                (base/"tools/pytest.ini").write_text("[pytest]\n")
                shutil.copytree(core.kit/"iceblock/.venv/lib/python3.14/site-packages",base/"lib")
            if deps:
                from . import supplies
                supplies.stage(deps,base,cwd)
            cmd=invocation(task,seen,env,cwd,base)
            args=cage(cmd,task,seen,base)
            if stop():raise Refused("Stopped before running a project test.")
            rc,out,err=process(args,cwd,env,folder,task["seconds"],stop)
            if debug:debug(rc,out,err)
            if kind=="xcode":
                bundle=base/"tests.xcresult"
                if bundle.resolve()!=bundle or not bundle.is_dir():return dict(status="INCONCLUSIVE",reason=reason(out,err))
                report=folder/"results"
                report.mkdir(mode=0o700)
                status,raw,messages=process([seen["xcresulttool"]["path"],"get","test-results","summary","--path",str(bundle)],base,env,report,30,stop)
                stats=json.loads(raw)
                counts_doc=dict(passed=stats["passedTests"],failed=stats["failedTests"],skipped=stats["skippedTests"],
                    errors=stats.get("expectedFailures",0))
                if status or stats["result"]!="Passed" and not counts_doc["failed"]:return dict(status="INCONCLUSIVE",reason="Xcode did not confirm a complete test run.")
            else:counts_doc=counts(kind,rc,out,err,base)
            if kind!="lake":
                for n in lookup:
                    if workspace.text(source,n)!=lookup[n]:
                        return dict(status="INCONCLUSIVE",reason="A runner changed a measured input in its copy.")
            return outcome(task,rc,counts_doc,out,err)
    except Refused as exc:
        if stop():raise
        return dict(status="INCONCLUSIVE",reason=str(exc)[:220])
    except TimeoutError:return dict(status="INCONCLUSIVE",reason="Test time or output limit exceeded.")
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError,ET.ParseError,RecursionError,
            OverflowError,RuntimeError,subprocess.SubprocessError,zipfile.BadZipFile,tarfile.TarError,csv.Error,ImportError):
        return dict(status="INCONCLUSIVE",reason="The isolated test could not produce a complete report.")
