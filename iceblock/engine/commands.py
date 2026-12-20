"""Project-neutral interface. Discovery never executes a checkout."""

import json
from pathlib import Path

from .evidence import Gap, require, slug
from .gate import ERRORS, check, reason
from .history import timeline
from .registry import KIT, canonical, inspect, key, pin, profile, safe, write


def show(value):
    print(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False))


def draft(root, feature):
    root = canonical(root)
    folder = profile(root, feature, create=True)
    require(not list(folder.iterdir()), "Draft or approval already exists. No files overwritten.")
    assets = safe(folder, "assets", directory=True, create=True)
    claim = dict(
        format="riptide-claim/1",
        feature=feature,
        version=1,
        behavior="",
        requirement=dict(id="", text="", authority="", references=[]),
        domain=dict(input="string", output="integer", limits=""),
        examples=[],
        faults={},
        sources=[],
        exclusions=[],
        standards=[],
    )
    driver = dict(
        kind="python",
        entry="assets/observe.py",
        timeout=15,
        support=[],
        policy="tracked",
        specimens=dict(good="a", faulty="b", subject="current"),
    )
    for name, data in (("claim.json", claim), ("driver.json", driver)):
        write(folder / name, (json.dumps(data, indent=2) + "\n").encode())
    write(folder / "guide.md", b"")
    write(assets / "observe.py", (KIT / "examples/driver-template.py").read_bytes())
    return dict(
        directory=str(folder),
        root=str(root),
        status="UNTESTED",
        next_step="Complete the independent rule, cases, adapter, controls and guide. Inspect before pinning.",
    )


def add_arguments(modes):
    for name, helptext in (
        ("draft", "Create a blank profile centrally, without touching the project"),
        ("inspect", "Preview the exact files and review fingerprint without approval"),
        ("pin", "Record an explicit review of a new profile version"),
        ("check", "Exercise one approved feature with controls and fresh replays"),
        ("history", "Check integrity and show recent local evidence for a feature"),
    ):
        p = modes.add_parser(name, help=helptext)
        p.add_argument("root", type=Path)
        p.add_argument("--feature", required=True)
        if name == "check":
            p.add_argument("--json", action="store_true")
        if name == "history":
            p.add_argument("--limit", type=int, default=20)
        if name == "pin":
            p.add_argument("--fingerprint", required=True)
            p.add_argument("--reviewer", required=True)


def dispatch(args):
    try:
        root, feature = canonical(args.root), slug(args.feature)
        if args.command == "draft":
            show(draft(root, feature))
        elif args.command == "inspect":
            show(inspect(root, feature))
        elif args.command == "pin":
            show(dict(review=pin(root, feature, args.fingerprint, args.reviewer)))
        elif args.command == "history":
            show(timeline(KIT, key(root), feature, args.limit))
        elif args.command == "check":
            report = check(root, feature)
            if args.json:
                show(report)
            else:
                print(report["outcome"], feature, "| controls", report["calibration"]["outcome"])
                for w in report.get("witnesses", []):
                    print(
                        " ",
                        w["id"],
                        "expected",
                        json.dumps(w["expected"]),
                        "observed",
                        json.dumps(w["observed"]),
                        "in both runs",
                    )
                if "reason" in report:
                    print(report["reason"])
                if "receipt" in report:
                    print("Evidence", KIT / report["receipt"])
            return report["exit_code"]
        else:
            raise Gap("Unknown operation.")
        return 0
    except ERRORS as error:
        show(dict(outcome="INCONCLUSIVE", reason=reason(error), exit_code=2))
        return 2
