"""Derive a reproducible menu of test recipes from indexed files. No project imports or hook execution."""
from __future__ import annotations
import ast
import csv
from collections import defaultdict
import json
from pathlib import PurePosixPath as P
import re
import subprocess
import tomllib
import xml.etree.ElementTree as ET
from . import qa_lab as lab, proof_tools, supplies
from .store import Refused, require
from .trials import digest

PY_INPUTS={"requirements.txt","requirements-test.txt","requirements-tests.txt","requirements-dev.txt","pyproject.toml"}
JS_INPUTS={"package.json","package-lock.json","yarn.lock","pnpm-lock.yaml","npm-shrinkwrap.json"}
MANIFESTS=PY_INPUTS|JS_INPUTS|{"setup.py","setup.cfg","pytest.ini","tox.ini","conftest.py","go.mod","go.sum",
    "Cargo.toml","Cargo.lock","build.rs","Package.swift","Package.resolved","project.pbxproj","contents.xcworkspacedata",
    "lakefile.lean","lakefile.toml","lean-toolchain","lake-manifest.json"}
TEST_PATTERN=re.compile(r"(?i)(^|[/._-])(tests?|__tests__|specs?|checks?|fixtures?|__fixtures__|benchmarks?)([/._-]|$)")
NAMES={"pytest":"Python · pytest and unittest", "node":"Node test runner", "node-counts":"Node counts",
    "python":"Python counts", "shell":"Shell counts", "lake":"Lean · Lake build", "swift":"Swift Package tests",
    "xcode":"Xcode · macOS tests", "go":"Go tests","cargo":"Rust · Cargo tests",
    "vitest":"Vitest", "jest":"Jest", "mocha":"Mocha"}
DISPLAY={"pytest":"pytest -q", "node":"node --test", "node-counts":"node", "python":"python -I",
         "shell":"Script", "swift":"swift test", "xcode":"xcodebuild test · macOS",
         "go":"go test ./...", "cargo":"cargo test --offline", "lake":"lake build",
         "vitest":"vitest run", "jest":"jest --runInBand", "mocha":"mocha"}
OTHER={"pom.xml":"Maven","build.gradle":"Gradle","build.gradle.kts":"Gradle","Gemfile":"Ruby","composer.json":"PHP",
       "mix.exs":"Elixir","pubspec.yaml":"Dart","CMakeLists.txt":"CMake"}
RISK={"setup.py","conftest.py","pyproject.toml","setup.cfg","Package.swift","project.pbxproj","lakefile.lean",
      "package.json","Cargo.toml","go.mod","build.rs"}

def protected(name):
    p=P(name)
    return (p.name in MANIFESTS or bool(TEST_PATTERN.search(name)) or p.suffix==".py" and p.name.startswith("test") or
            p.suffix.lower() in {".xcscheme",".xctestplan",".xcconfig",".sh",".bash",".zsh",".lock"}
            or p.name.endswith("Tests.swift") or p.name.startswith(("jest.config","vite.config","vitest.config","playwright.config")))

def description(v):
    if v.get("sourceOnly"):return ["Source checks only · runtime disabled by request"]
    if v["kind"]=="plan":return ["Planning only · no test execution"]
    output=["Iceblock · structure and source checks"]
    suffix={P(f).suffix.lower() for f in v["files"]}
    if suffix&{".html",".htm"}:output.append("Playwright and Chromium · local page interactions")
    if suffix&{".py",".js",".mjs",".cjs",".ts",".cts",".mts"}:output.append("Isolated functions and Hypothesis · supported examples and properties")
    if ".py" in suffix:output.append("Z3 and Lean · integer rules with consistent examples")
    if ".lean" in suffix:output.append("Lean · supported theorems and their axioms")
    if ".swift" in suffix:output.append("Swift · syntax and test targets")
    if suffix&{".json",".toml",".csv",".tsv",".jsonl",".ndjson",".md",".txt"}:output.append("Data and text checks · values selected from your goal")
    if v.get("features"):output.append("Reviewed Iceblock procedures · "+str(len(v["features"])))
    return output

def python_cases(text):
    try:tree=ast.parse(text)
    except (SyntaxError,ValueError,RecursionError):return 0
    def test(node):return isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith("test")
    total=sum(1 for item in tree.body if test(item))
    for item in tree.body:
        if isinstance(item,ast.ClassDef):
            total+=sum(1 for c in item.body if test(c))
    return total

def command(task):
    cmd=DISPLAY[task["kind"]]
    if task["kind"]=="shell":cmd=lab.SHELLS[P(task["entries"][0]).suffix]
    if task["kind"] in ("pytest","python","node","node-counts","shell","xcode"):
        cmd+=" "+" ".join(json.dumps(n,ensure_ascii=False) for n in task["entries"][:4])
        if len(task["entries"])>4:cmd+=" + "+str(len(task["entries"])-4)+" more"
    return cmd

def discover(core,v,files,*,explicit=False):
    """Read manifests as data. Only a fixed recipe can become an approval request."""
    names=set(files)
    tasks=[]
    gaps=[]
    if v["kind"]=="plan" or v["sourceOnly"] or explicit:return tasks,gaps
    if v.get("form")=="files" and not v.get("whole"):
        return [],["The selection is partial. Package tests require the whole project."] if any(protected(n) for n in names) else []
    if v.get("iceSkipped") and any("stale" in item["reason"] for item in v["iceSkipped"]):
        return [],["A stale Iceblock approval blocks new test execution in this checkout."]
    registered=set(v.get("protected",[])) if v.get("features") else set()
    def nearest(name,markers):
        for parent in P(name).parents:
            if any(str(parent/f) in names for f in markers):return str(parent)
        return "."
    def text(name):
        value=files[name]
        require(len(value)<=2_000_000,"A manifest or test is too large for automatic setup.")
        return value
    def path(root,name):return str(P(root)/name)
    def group(root,entries):
        return sorted(str(P(n).relative_to(root)) for n in entries)
    def add(kind,root,entries,why,*,minimum=1,extra=(),packages=()):
        spec=dict(kind=kind,label=NAMES[kind],root=root,entries=list(entries),why=why,
                  seconds=lab.TIMEOUT.get(kind,60),minimum=minimum,extra=sorted(set(extra)),
                  packages=list(packages),host=kind in lab.APPLE)
        if any(p["source"]!="local" for p in packages):spec["online"]=True
        try:
            spec["runtime"]=lab.runtime(core,kind,spec["extra"])
        except (KeyError,Refused,ValueError,OSError,RuntimeError,subprocess.SubprocessError):
            gaps.append(NAMES[kind]+" · the local tool or its pinned dependencies are unavailable or changed.")
            return
        spec.update(command=command(spec))
        spec["id"]=digest(spec)[:20]
        tasks.append(spec)
    grouped=defaultdict(list)
    def collect(n):
        p=P(n)
        suffix=p.suffix
        base=p.name
        if n in registered:return
        if base in OTHER:gaps.append(OTHER[base]+" · no automatic native test driver for this manifest.")
        if base in {"lakefile.toml","lakefile.lean","Package.swift","go.mod","Cargo.toml"}:
            grouped[(base,str(p.parent))].append(n)
        if suffix==".xcscheme" and len(p.parts)>=4 and p.parts[-3:-1]==("xcshareddata","xcschemes"):
            grouped[("xcode",str(p.parents[3]))].append(n)
        if base=="package.json":grouped[("js",str(p.parent))]
        if not (TEST_PATTERN.search(n) or p.name in ("test.py","tests.py") or
                p.name.startswith("test") and suffix==".py"):return
        if suffix not in (".py",".js",".cjs",".mjs",".ts",".cts",".mts",".tsx",".jsx",*lab.SHELLS):return
        if base in ("__init__.py","conftest.py"):return
        source=text(n)
        if not source.strip():return
        if all(x in source for x in ("passed","failed","skipped")) and not re.search(
                r"(?m)(?:^|\s)(?:async )?def test|node:test",source):
            kind="python" if suffix==".py" else "shell" if suffix in lab.SHELLS else "node-counts"
            if kind=="node-counts" and suffix not in (".js",".mjs",".cjs"):return
            if kind=="shell" and not source.startswith("#!"):return
            extra={x.lower() for x in re.findall(r"\bFROSTBOLT_(LEAN|LAKE|Z3|NODE)\b",source)}
            if kind=="shell":extra.update(re.findall(r"(?m)^\s*(lean|lake|z3|node)\s",source))
            add(kind,".",[n],"Test entry reports passed, failed and skipped counts.",extra=extra)
        elif suffix==".py" and (python_cases(source) or "unittest.TestCase" in source or "pytest.mark" in source):
            grouped[("py",nearest(n,PY_INPUTS))].append(n)
        elif suffix in (".js",".cjs",".mjs",".ts",".cts",".mts",".tsx",".jsx"):
            if re.search(r"""["']node:test["']|\b(?:test|it|describe)\s*\(""",source):
                grouped[("js",nearest(n,{"package.json"}))].append(n)
        elif suffix in lab.SHELLS:
            gaps.append("A custom shell test lacks a supported count report. It was left idle.")
    for n in sorted(names):
        try:collect(n)
        except Refused as exc:gaps.append(str(exc))
    for (category,root),selected in sorted(grouped.items()):
        try:
            if category=="py":
                manifests={f:text(path(root,f)) for f in sorted(PY_INPUTS) if path(root,f) in names}
                packages=supplies.python_specs(manifests)
                extra={x.lower() for n in selected for x in re.findall(r"\bFROSTBOLT_(LEAN|LAKE|Z3|NODE)\b",text(n))}
                add("pytest",root,group(root,selected),"Found Python test cases. Prepare pytest and the private proof libraries.",
                    minimum=sum(max(1,python_cases(text(n))) for n in selected),packages=packages,extra=extra)
            if category=="js":
                file=path(root,"package.json")
                config=json.loads(text(file)) if file in names else {}
                script=config.get("scripts",{}).get("test","")
                declared={**config.get("dependencies",{}),**config.get("devDependencies",{})}
                standard=[n for n in selected if re.search(r"""["']node:test["']""",text(n))]
                known=next((k for k in lab.NODE_TOOLS if re.fullmatch(rf"{k}(?: (?:run|--runInBand|--no-cache))?",script.strip())),None)
                lock=path(root,"package-lock.json")
                if not selected and not known:
                    if script and "no test specified" not in script:gaps.append("The package test command has no supported entry. No npm script was run.")
                    continue
                packages=supplies.npm_specs(text(lock)) if declared and lock in names else []
                if known:
                    require(any(row["key"]=="node_modules/"+known for row in packages),
                        "A framework was detected without a usable npm lock. No package script ran.")
                    add(known,root,group(root,selected),"Run the locked framework directly. Install hooks and npm scripts are off.",packages=packages)
                elif standard:
                    add("node",root,group(root,standard),"Found explicit node:test imports.",minimum=len(standard),packages=packages)
                    if len(standard)<len(selected):gaps.append("Some JavaScript tests use another framework.")
                if selected and not known and not standard:gaps.append("An unrecognized JavaScript test framework needs separate evidence.")
                if script and not known and not re.fullmatch(r"node --test(?: [\w./*-]+)*",script.strip()) and "no test specified" not in script:
                    gaps.append("Custom package commands were ignored. Only the listed test entries are eligible.")
            if category in ("lakefile.lean","lakefile.toml"):
                chain=path(root,"lean-toolchain")
                require(chain not in names or text(chain).strip()==proof_tools.TOOLCHAIN,"Lake · this project specifies another Lean compiler.")
                manifest=text(selected[0])
                if category.endswith("lean"):
                    if not re.search(r"(?m)^\s*package\s",manifest):continue
                    require(not re.search(r"(?m)^\s*require\s",manifest),"Lake · external package dependencies need independent review.")
                else:
                    table=tomllib.loads(manifest)
                    require(table.get("name") and not table.get("require"),"Lake · invalid or externally dependent package.")
                add("lake",root,[category],"Found a Lean package. Build offline, separate from theorem checking.",minimum=0)
            if category=="Package.swift":
                src=text(selected[0])
                if not re.search(r"\.testTarget\s*\(",src):continue
                if not any(n.endswith(".swift") and P(n).is_relative_to(root) and
                    ("Tests" in P(n).parts or n.endswith("Tests.swift")) for n in names):continue
                require(not re.search(r"\.package\s*\(",src),"Swift · external package resolution needs independent review.")
                add("swift",root,["Package.swift"],"Swift package declares test targets and the index includes test sources.")
            if category=="xcode":
                for name in selected:
                    scheme=P(name)
                    container=scheme.parents[2]
                    if container.suffix not in (".xcodeproj",".xcworkspace"):continue
                    marker=container/("project.pbxproj" if container.suffix==".xcodeproj" else "contents.xcworkspacedata")
                    if str(marker) not in names:continue
                    manifest=text(name)
                    require("<!DOCTYPE" not in manifest.upper() and "<!ENTITY" not in manifest.upper() and
                        re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. +()-]{0,95}",scheme.stem),"Unsupported Xcode scheme.")
                    scheme_info=ET.fromstring(manifest)
                    if not any(t.get("skipped","NO")=="NO" for t in scheme_info.findall(".//TestAction/Testables/TestableReference")):continue
                    add("xcode",root,[container.name,scheme.stem],"Shared Xcode scheme with an enabled test action. macOS destination only.")
            if category=="go.mod" and any(n.endswith("_test.go") and P(n).is_relative_to(root) for n in names):
                add("go",root,["go.mod"],"Found Go module tests. External modules and cgo are off.")
            if category=="Cargo.toml" and any(P(n).is_relative_to(root) and n.endswith(".rs") and
                ("tests" in P(n).parts or "#[test]" in text(n)) for n in names):
                add("cargo",root,["Cargo.toml"],"Found Rust unit or integration tests. Cargo runs offline.")
        except Refused as exc:gaps.append(str(exc))
        except (OSError,ValueError,KeyError,TypeError,AttributeError,RuntimeError,OverflowError,IndexError,ET.ParseError,csv.Error,ImportError):
            gaps.append("A "+category+" package could not be prepared safely. No project command was inferred.")
    # The entire list of remote identities must fit in the owner's chat before
    # approval. A truncated package list must never become authorization.
    if sum(len(p["name"])+len(p["version"])+12 for t in tasks for p in t["packages"] if p["source"]!="local")>7600:
        tasks=[t for t in tasks if not t.get("online")]
        gaps.append("The list of remote dependencies is too long to show safely in chat. Offline checks remain available.")
    if len(tasks)>64:
        return [],[*gaps,"More than 64 independent test procedures were identified. Built-in checks continue across all files."]
    return tasks,list(dict.fromkeys(gaps))
