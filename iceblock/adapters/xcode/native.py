"""Reviewed Iceblock counts entry. The draft tool copies this file into one trusted checkout.

Runs only under a pinned, exact-root Iceblock procedure on macOS. A scratch copy
isolates normal build products, not arbitrary code. Never run untrusted schemes.
"""

from hashlib import sha256
from pathlib import Path
import os
import re
import secrets
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

# An installed native entry is invoked by Iceblock's isolated virtual environment.
if __name__ == "__main__":
    if not sys.flags.isolated or Path(sys.executable).parts[-3:] != (".venv", "bin", "python"):
        raise SystemExit("Use iceblock review on a trusted, approved feature.")
    sys.path.insert(0, str(Path(sys.executable).absolute().parents[2]))

from engine.evidence import Gap, encode, label, parse, require, same, slug
from engine.registry import KIT, key, read, safe, utc, write
from workflow import procedure

SCHEMA = "0.5.0"
MAC = "platform=macOS"
SIM = re.compile(r"platform=iOS Simulator,id=([A-Fa-f0-9]{8}-(?:[A-Fa-f0-9]{4}-){3}[A-Fa-f0-9]{12})")
CASE = re.compile(r"test://com\.apple\.xcode/[^/\s]+/[^/\s]+/[^/\s]+(?:/[^/\s]+)+")
SCHEME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_. +()-]{0,95}")
MAX_FILE = 32 * 1024 * 1024
MAX_INPUT = 128 * 1024 * 1024
ERRORS = (
    ValueError,
    OSError,
    UnicodeError,
    IndexError,
    KeyError,
    TypeError,
    ET.ParseError,
    RecursionError,
    RuntimeError,
    OverflowError,
    AttributeError,
    subprocess.SubprocessError,
)


def relative(name):
    parts = label(name, 512).split("/")
    require(
        all(
            p
            and p == p.strip()
            and not p.startswith((".", "-"))
            and "\\" not in p
            and ":" not in p
            and p not in ("DerivedData", "xcuserdata")
            for p in parts
        ),
        "Use a plain, non-hidden checkout-relative path.",
    )
    return name


def marker(container):
    name = Path(relative(container))
    if name.name == "Package.swift":
        return "package", container
    if name.suffix == ".xcodeproj":
        return "project", container + "/project.pbxproj"
    if name.suffix == ".xcworkspace" and name.parent.suffix != ".xcodeproj":
        return "workspace", container + "/contents.xcworkspacedata"
    raise Gap("Choose an Apple package, Xcode project or top-level workspace.")


def inspect_marker(root, container):
    """Cheap, read-only hint. It grants no authority to run or select anything."""
    kind, name = marker(container)
    source = read(root, name, 4 * 1024 * 1024)
    if kind == "package":
        data = re.sub(r"//[^\n]*|/\*.*?\*/", "", source.decode(), flags=re.S)
        require(
            "import PackageDescription" in data
            and re.search(r"\.testTarget\s*\(", data)
            and re.search(r"\.(macOS|iOS)\s*\(", data),
            "No declared Apple test target. Prefer the package's own test procedure.",
        )
    elif kind == "project":
        require(
            b"PBXProject" in source and b"PBXNativeTarget" in source, "Missing native Xcode project."
        )
    else:
        require(ET.fromstring(source).tag == "Workspace", "Invalid Xcode workspace.")
    return kind, name, source


def workspace_projects(data, container, files):
    """Limit workspace project selection to reviewed relative file references."""
    outer = Path(container).parent
    projects = set()

    def visit(node, parent):
        for item in node:
            require(item.tag in ("FileRef", "Group"), "Unsupported workspace entry.")
            base, sep, loc = item.get("location", "").partition(":")
            require(sep and base in ("group", "container"), "External workspace location.")
            path = outer if base == "container" else parent
            if loc:
                path = path / relative(loc)
            if item.tag == "Group":
                visit(item, path)
            elif path.suffix == ".xcodeproj":
                require(str(path / "project.pbxproj") in files, "Unlisted workspace project.")
                projects.add(str(path))

    visit(ET.fromstring(data), outer)
    require(projects, "No reviewed project in this workspace.")
    return projects


def scheme_tests(root, kind, container, data, scheme, files):
    projects = {container} if kind == "project" else workspace_projects(data, container, files)
    schemes = [f for f in files if f.endswith("/xcshareddata/xcschemes/" + scheme + ".xcscheme")]
    require(len(schemes) == 1, "Include exactly one matching shared .xcscheme.")
    owner = schemes[0].split("/xcshareddata/")[0]
    require(owner in projects or owner == container, "Scheme belongs to a different project.")
    tree = ET.fromstring(read(root, schemes[0], 512 * 1024))
    action = tree.find("TestAction")
    require(tree.tag == "Scheme" and action is not None, "Missing scheme TestAction.")
    relative_to = Path(owner).parent

    def reference(value):
        base, sep, name = value.partition(":")
        require(sep and base == "container", "Unsupported scheme reference.")
        return str(relative_to / relative(name))

    for ref in tree.iter("BuildableReference"):
        require(
            reference(ref.get("ReferencedContainer", "")) in projects,
            "Scheme references a project outside the reviewed inputs.",
        )
    targets = [
        item.find("BuildableReference")
        for item in action.findall("Testables/TestableReference")
        if item.get("skipped", "NO") == "NO"
    ]
    plans = action.findall("TestPlans/TestPlanReference")
    require(not (targets and plans) and len(plans) <= 1, "Use one unambiguous scheme test action.")
    project_refs = set()
    for target in targets:
        require(target is not None, "Incomplete XCTest target.")
        project_refs.add(reference(target.get("ReferencedContainer", "")))
    for plan in plans:
        path = reference(plan.get("reference", ""))
        require(path in files and path.endswith(".xctestplan"), "Include the reviewed test plan.")
        definition = parse(read(root, path, 512 * 1024))
        for test in definition["testTargets"]:
            if test.get("enabled", True) is True:
                project_refs.add(reference(test["target"]["containerPath"]))
    require(project_refs and project_refs <= projects, "No matching active test targets.")
    for name in project_refs:
        pbx = read(root, name + "/project.pbxproj", 4 * 1024 * 1024)
        require(
            b"PBXNativeTarget" in pbx and b"com.apple.product-type.bundle.unit-test" in pbx,
            "Include a reviewed Xcode unit test target definition.",
        )


def plan_inputs(root, container, scheme, destination, expected, files):
    require(SCHEME.fullmatch(label(scheme)), "Name one scheme.")
    require(
        destination == MAC or SIM.fullmatch(label(destination)),
        "Use the local Mac or one specific iOS Simulator UUID.",
    )
    require(
        type(expected) is list
        and 0 < len(expected) <= 240
        and all(CASE.fullmatch(label(item, 512)) for item in expected)
        and len(set(expected)) == len(expected),
        "List the exact, unique XCTest case URLs.",
    )
    require(
        type(files) is list
        and 1 <= len(files) <= 256
        and len({relative(f).casefold() for f in files}) == len(files),
        "List distinct, reviewed input files.",
    )
    kind, name, data = inspect_marker(root, container)
    require(name in files, "Include the container's manifest in files.")
    if kind == "package":
        requested = "macOS" if destination == MAC else "iOS"
        text = re.sub(r"//[^\n]*|/\*.*?\*/", "", data.decode(), flags=re.S)
        require(
            re.search(r"\." + requested + r"\s*\(", text),
            "This package does not declare the requested Apple platform.",
        )
        require(
            all(Path(f).is_relative_to(Path(name).parent) for f in files),
            "Keep Swift package inputs within its own directory.",
        )
    else:
        scheme_tests(root, kind, container, data, scheme, files)
    require(
        any(
            f.endswith((".swift", ".m", ".mm")) and f != name and b"XCTest" in read(root, f, MAX_FILE)
            for f in files
        ),
        "Include the XCTest source that exercises this feature.",
    )
    return kind


def version(env, cwd):
    require(sys.platform == "darwin", "Xcode evidence requires macOS.")
    tool = subprocess.run(
        ["/usr/bin/xcodebuild", "-version"],
        cwd=cwd,
        env=env,
        timeout=20,
        capture_output=True,
        stdin=subprocess.DEVNULL,
    )
    match = re.fullmatch(
        r"Xcode (\d+(?:\.\d+){0,3})\nBuild version ([A-Za-z0-9]+)", tool.stdout.decode().strip()
    )
    require(tool.returncode == 0 and match, "Select a full, initialized Xcode installation.")
    return " ".join(match.groups())


def environment(home):
    return dict(
        PATH="/usr/bin:/bin:/usr/sbin:/sbin",
        LANG="en_US.UTF-8",
        LC_ALL="en_US.UTF-8",
        TZ="UTC",
        HOME=str(home),
        TMPDIR=str(home),
        XDG_CACHE_HOME=str(home),
        GIT_TERMINAL_PROMPT="0",
        GIT_CONFIG_GLOBAL="/dev/null",
        GIT_CONFIG_NOSYSTEM="1",
    )


def make_spec(feature, container, scheme, destination, release, tests, files, patterns):
    size = len(tests)
    return dict(
        version=1,
        runner="python",
        entry="qa/iceblock_xcode_" + slug(feature) + ".py",
        args=[feature, container, scheme, destination, release, *tests],
        format="counts",
        min_passed=size,
        min_total=size,
        max_skipped=0,
        protected=files,
        test_globs=patterns,
        timeout=480,
        env={},
    )


def authorized(root, argv):
    require(len(argv) >= 6, "A pinned Xcode procedure is required.")
    feature, container, scheme, dest, release, *tests = argv
    plan = procedure.snapshot(root, slug(feature))
    spec = plan.spec
    wanted = make_spec(
        feature, container, scheme, dest, release, tests, spec["protected"], spec["test_globs"]
    )
    wanted["version"] = spec["version"]
    require(
        same(spec, wanted) and safe(root, spec["entry"]) == Path(__file__).absolute(),
        "Native entry or arguments differ from the approved procedure.",
    )
    require(
        set(plan.inputs["files"]) == {spec["entry"], *spec["protected"]},
        "Review every new input explicitly before running this scheme.",
    )
    kind = plan_inputs(root, container, scheme, dest, tests, spec["protected"])
    scratch = Path(os.environ["TMPDIR"]).resolve(strict=True)
    require(
        scratch.parent == safe(KIT, "scratch", directory=True)
        and scratch.name.startswith("qa-")
        and os.environ["HOME"] == os.environ["TMPDIR"]
        and not scratch.is_relative_to(root),
        "Use Iceblock's private scratch environment outside the checkout.",
    )
    return plan, kind, scratch


def copy_inputs(root, target, plan):
    total = 0
    for name, expected in plan.inputs["files"].items():
        if name == plan.spec["entry"]:
            continue
        path = relative(name)
        data = read(root, path, MAX_FILE)
        total += len(data)
        require(
            total <= MAX_INPUT and sha256(data).hexdigest() == expected,
            "Changed or oversized build inputs.",
        )
        dest = target / path
        dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        write(dest, data)


def build_command(kind, container, scheme, dest, derived, bundle):
    argv = ["/usr/bin/xcodebuild", "test"]
    if kind != "package":
        argv += ["-" + kind, container]
    return argv + [
        "-scheme",
        scheme,
        "-destination",
        dest,
        "-derivedDataPath",
        str(derived),
        "-resultBundlePath",
        str(bundle),
        "-disableAutomaticPackageResolution",
        "-skipPackageUpdates",
        "-parallel-testing-enabled",
        "NO",
        "CODE_SIGNING_ALLOWED=NO",
    ]


# A success needs matching process, summary, configuration and individual test evidence.
def one(items, what):
    require(
        type(items) is list and len(items) == 1 and type(items[0]) is dict, "Expected one " + what + "."
    )
    return items[0]


def counts(row):
    keys = ("passedTests", "failedTests", "skippedTests", "expectedFailures")
    require(all(type(row[k]) is int and row[k] >= 0 for k in keys), "Invalid count.")
    require(
        row["expectedFailures"] == row["skippedTests"] == 0, "Unexpected skips or expected failures."
    )
    return dict(passed=row["passedTests"], failed=row["failedTests"], skipped=0)


def case_results(node, found, parent=""):
    allowed = {
        "": {"Test Plan"},
        "Test Plan": {"Unit test bundle"},
        "Unit test bundle": {"Test Suite", "Test Case"},
        "Test Suite": {"Test Suite", "Test Case"},
    }
    kind = node["nodeType"]
    require(
        kind in allowed[parent] and node["result"] in ("Passed", "Failed"),
        "Unsupported test node or result.",
    )
    children = node.get("children", [])
    require(type(children) is list, "Missing test tree.")
    failed = node["result"] == "Failed"
    if kind == "Test Case":
        url = node["nodeIdentifierURL"]
        require(CASE.fullmatch(url) and url not in found, "Duplicate or malformed test identity.")
        require(
            all(
                child["nodeType"] == "Failure Message" and not child.get("children")
                for child in children
            )
            and bool(children) == failed,
            "Unsupported test detail, retry or contradiction.",
        )
        found[url] = failed
    else:
        statuses = [case_results(child, found, kind) for child in children]
        require(statuses and failed == any(statuses), "Incomplete or inconsistent test hierarchy.")
    return failed


def interpret(summary, tree, scheme, destination, expected, start, finish, status):
    require(
        type(summary) is dict and type(tree) is dict and type(status) is int,
        "Missing structured evidence.",
    )
    require(summary["title"] == "Test - " + scheme, "Scheme mismatch.")
    require(
        all(type(summary[k]) in (int, float) for k in ("startTime", "finishTime"))
        and start - 1 <= summary["startTime"] <= summary["finishTime"] <= finish + 1,
        "Stale or inconsistent test timestamps.",
    )
    require(summary["runtimeWarnings"] == [], "Investigate Xcode runtime warnings.")
    config = one(summary["devicesAndConfigurations"], "device and test configuration")
    device = one(tree["devices"], "destination")
    testplan = one(tree["testPlanConfigurations"], "test configuration")
    require(
        same(device, config["device"])
        and same(testplan, config["testPlanConfiguration"])
        and label(testplan["configurationId"])
        and label(device["deviceId"]),
        "Device or test configuration mismatch.",
    )
    if destination == MAC:
        require(device["platform"] == "macOS", "Unexpected test platform.")
    else:
        simulator = SIM.fullmatch(destination)
        require(
            simulator
            and device["platform"] in ("iOS", "iOS Simulator")
            and device["deviceId"].lower() == simulator[1].lower(),
            "Simulator mismatch.",
        )
    totals = counts(summary)
    require(
        same(totals, counts(config))
        and type(summary["totalTestCount"]) is int
        and summary["totalTestCount"] == sum(totals.values()) == len(expected) > 0,
        "Missing or inconsistent test totals.",
    )
    found = {}
    plan = one(tree["testNodes"], "test plan")
    failed = case_results(plan, found)
    require(
        set(found) == set(expected) and sum(found.values()) == totals["failed"],
        "The exact reviewed XCTest cases did not run once each.",
    )
    failures = summary["testFailures"]
    require(
        type(failures) is list
        and {item["testIdentifierURL"] for item in failures}
        == {url for url, flag in found.items() if flag},
        "Contradictory failure list.",
    )
    require(
        summary["result"] == ("Failed" if failed else "Passed") and status == (65 if failed else 0),
        "Xcode exit or test status disagrees with its evidence.",
    )
    return totals


def read_view(name, cwd, env, folder, bundle):
    args = [
        "/usr/bin/xcrun",
        "xcresulttool",
        "get",
        "test-results",
        name,
        "--schema-version",
        SCHEMA,
        "--path",
        str(bundle),
        "--compact",
    ]
    with (folder / (name + ".json")).open("xb") as out, (folder / (name + ".err")).open("xb") as err:
        proc = subprocess.run(
            args, cwd=cwd, env=env, timeout=30, stdin=subprocess.DEVNULL, stdout=out, stderr=err
        )
        require(proc.returncode == 0 and err.tell() == 0, "Could not read xcresulttool " + name + ".")
    return parse(read(folder, name + ".json", 8 * 1024 * 1024))


def run(root, argv):
    plan, kind, scratch = authorized(root, argv)
    feature, container, scheme, dest, release, *expected = argv
    env = environment(scratch)
    require(version(env, scratch) == release, "Xcode version changed. Seek a fresh procedure review.")
    target = scratch / "input"
    target.mkdir(mode=0o700)
    copy_inputs(root, target, plan)
    cwd = target / Path(container).parent if kind == "package" else target
    base = safe(KIT, "adapters/xcode/results/" + key(root) + "/" + feature, directory=True, create=True)
    folder = base / (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(8))
    folder.mkdir(mode=0o700)
    bundle = folder / "Report.xcresult"
    record = dict(
        schema=SCHEMA,
        started=utc(),
        approval=plan.approval,
        revision=plan.revision,
        project=key(root),
        feature=feature,
        scheme=scheme,
        xcode=release,
        destination=dest,
        state="INCONCLUSIVE",
    )
    try:
        argv_build = build_command(kind, container, scheme, dest, scratch / "build", bundle)
        start = time.time()
        with (folder / "build.log").open("xb") as out:
            build = subprocess.run(
                argv_build,
                cwd=cwd,
                env=env,
                timeout=360,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
            )
        finish = time.time()
        record["exit"] = build.returncode
        require(bundle.is_dir() and not bundle.is_symlink(), "Missing new result bundle.")
        summary, tree = (read_view(name, cwd, env, folder, bundle) for name in ("summary", "tests"))
        values = interpret(summary, tree, scheme, dest, expected, start, finish, build.returncode)
        record.update(counts=values, state="XCTEST_FAILED" if values["failed"] else "XCTEST_PASSED")
        if values["failed"]:
            raise Gap(f"{values['failed']} reviewed XCTest cases failed. Independent replay required.")
        return values
    except ERRORS as exc:
        record["reason"] = str(exc) if isinstance(exc, Gap) else type(exc).__name__
        raise Gap(record["reason"] + " Private evidence: " + str(folder)) from None
    finally:
        write(folder / "result.json", dict(record, finished=utc()))


def main():
    os.umask(0o077)
    try:
        result = run(Path.cwd().resolve(strict=True), sys.argv[1:])
        print(encode(result).decode())
        return 0
    except ERRORS as exc:
        print(
            str(exc) if isinstance(exc, Gap) else "Incomplete Xcode run (" + type(exc).__name__ + ").",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
