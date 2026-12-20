"""Probe project structure or stage a new, inactive Xcode counts procedure."""

import argparse
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(HERE)]
from engine.evidence import Gap, encode, fields, parse, require, slug
from engine.registry import KIT, canonical, key, read, safe, write
from workflow import procedure
import native


def probe(root, container):
    """No subprocesses, recursive scans, approvals, file writes or scheme discovery."""
    names = (
        [container]
        if container
        else sorted(
            p.name
            for p in root.iterdir()
            if p.name == "Package.swift" or p.suffix in (".xcodeproj", ".xcworkspace")
        )
    )
    candidates = []
    for name in names:
        try:
            kind, _, _ = native.inspect_marker(root, name)
        except native.ERRORS:
            if container:
                raise Gap("No supported Apple test container at that exact path.") from None
        else:
            candidates.append({"type": kind, "container": name})
    return dict(
        candidates=candidates,
        action="review target" if candidates else "skip",
        selected=False,
        ran=False,
    )


def draft(root, feature, data, stage):
    fields(data, "feature", "container", "scheme", "destination", "tests", "files", "test_globs")
    require(slug(feature) == data["feature"], "Feature mismatch.")
    require(root != KIT and not KIT.is_relative_to(root), "Keep Iceblock outside the target.")
    container, scheme, dest = data["container"], data["scheme"], data["destination"]
    tests, files, patterns = data["tests"], data["files"], data["test_globs"]
    kind = native.plan_inputs(root, container, scheme, dest, tests, files)
    spec = native.make_spec(
        feature, container, scheme, dest, "record at staging", tests, files, patterns
    )
    procedure.validate(spec)
    entry = root / spec["entry"]
    folder = KIT / "procedures" / key(root) / feature
    require(
        not (root / "qa").is_symlink() and not entry.is_symlink() and not entry.exists(),
        "Refusing to replace an existing or linked entry.",
    )
    require(
        not folder.exists() and not folder.is_symlink(),
        "There is already a procedure for this feature.",
    )
    monitored = [native.relative(f) for f in procedure.monitored(root, spec) if f != spec["entry"]]
    require(
        set(monitored) == set(files),
        "List every matching file explicitly before staging. Patterns monitor future additions.",
    )
    require(
        sum(len(read(root, f, native.MAX_FILE)) for f in monitored) <= native.MAX_INPUT,
        "Narrow the build inputs.",
    )
    require(len(encode(spec)) <= 32000, "Plan exceeds Iceblock's procedure size.")
    if stage:
        require(KIT == ROOT, "Install this adapter inside Iceblock before staging a procedure.")
        with tempfile.TemporaryDirectory(prefix="iceblock-xcode-") as temp:
            spec["args"][4] = native.version(native.environment(temp), Path(temp))
        safe(root, "qa", directory=True, create=True)
        entry = safe(root, spec["entry"])
        folder = procedure.directory(root, feature, create=True)
        source = read(HERE, "native.py")
        write(entry, source)
        try:
            write(folder / "native.json", spec)
        except Exception:
            if not entry.is_symlink() and entry.read_bytes() == source:
                entry.unlink()
            raise
    return dict(
        kind=kind,
        staged=stage,
        approved=False,
        ran=False,
        entry=spec["entry"],
        procedure=str(folder / "native.json"),
        monitored=monitored,
        spec=spec,
    )


def main():
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = cli.add_subparsers(dest="action", required=True)
    scan = commands.add_parser(
        "probe", help="Top-level hints only, never invokes Xcode.", allow_abbrev=False
    )
    scan.add_argument("root")
    scan.add_argument("--container", help="Inspect this exact relative path, including in a monorepo.")
    setup = commands.add_parser(
        "draft", help="Preview only unless --stage is explicitly given.", allow_abbrev=False
    )
    setup.add_argument("root")
    setup.add_argument("--feature", required=True)
    setup.add_argument("--plan", required=True, type=Path)
    setup.add_argument(
        "--stage",
        action="store_true",
        help="Record the selected Xcode build and create a new unapproved entry and procedure.",
    )
    args = cli.parse_args()
    try:
        root = canonical(args.root)
        if args.action == "probe":
            answer = probe(root, args.container)
        else:
            data = parse(read(args.plan.absolute().parent, args.plan.name, 32768))
            answer = draft(root, args.feature, data, args.stage)
        print(encode(answer).decode())
        return 0
    except native.ERRORS as exc:
        reason = str(exc) if isinstance(exc, Gap) else type(exc).__name__
        print(encode(dict(error=reason, approved=False, ran=False)).decode(), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
