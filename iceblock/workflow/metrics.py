"""Quality accounting. Scores cannot authorize a procedure or create a project verdict."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import re

from engine.evidence import digest, fields, label, parse, require, same, slug
from engine.history import audit
from engine.registry import KIT, canonical, key, read, safe
from .display import RUN, recheck

PASS = {"TESTED", "VERIFIED"}
DECISIVE = PASS | {"VIOLATION"}
VALID = DECISIVE | {"UNTESTED", "INCONCLUSIVE"}


def rate(a, b):
    return round(a / b, 1) if a is not None and b else None


def tally(rows):
    total = len(rows)
    require(total > 0, "Empty plan.")
    successes = 0
    stats = Counter()
    for r in rows:
        truth, answer = r["expected"], r["actual"]
        require(truth in VALID and (answer is None or answer in VALID), "Unknown label.")
        exact = truth == answer and r["matches"] and r["evidence"]
        finished = r["complete"] and r["evidence"] and answer in DECISIVE
        stats["correct_decisions"] += int(exact)
        stats["incomplete"] += int(not finished)
        stats["missing_trials"] += int(r.get("missing", False))
        stats["unresolved"] += int(answer not in DECISIVE)
        stats["defects"] += int(truth == "VIOLATION")
        stats["healthy"] += int(truth in PASS)
        stats["expected_gaps"] += int(truth not in DECISIVE)
        stats["false_passes"] += int(answer in PASS and truth not in PASS)
        stats["false_alarms"] += int(answer == "VIOLATION" and truth != "VIOLATION")
        stats["missed_defects"] += int(truth == "VIOLATION" and answer != "VIOLATION")
        stats["detected_defects"] += int(truth == "VIOLATION" and exact)
        stats["unsubstantiated_defects"] += int(truth == answer == "VIOLATION" and not exact)
        stats["unsupported_passes"] += int(answer in PASS and not (finished and exact))
        stats["proof_overclaims"] += int(answer == "VERIFIED" and truth != "VERIFIED")
        stats["evidence_gaps"] += int(not r["evidence"])
        successes += int(exact and finished)
    token_values = [r["tokens"] for r in rows]
    require(all(v is None or type(v) is int and v >= 0 for v in token_values), "Bad token usage.")
    cost = sum(token_values) if None not in token_values else None
    return dict(
        attempts=total,
        successful=successes,
        **stats,
        tokens=cost,
        tokens_per_success=rate(cost, successes),
        tokens_per_correct_decision=rate(cost, stats["correct_decisions"]),
    )


def benchmark(run, seal):
    from benchmarks.quality.runner import replay

    data = replay(run, seal)
    rows = data["rows"]

    def group(items):
        result = tally(
            [
                dict(
                    expected=r["expected"],
                    actual=r["actual"],
                    complete=r["complete"],
                    matches=r["correct"],
                    evidence=True,
                    tokens=0,
                )
                for r in items
            ]
        )
        # A failing native suite can flag a real issue yet leave the whole review incomplete.
        result.update(
            native_detected=sum(r["native_exit"] == 1 and r["expected"] == "VIOLATION" for r in items),
            marker_exposures=sum(r["exposed"] for r in items),
        )
        return result

    return dict(
        source="deterministic",
        design=data["design"],
        run=run,
        seal_sha256=seal,
        current_engine=data["current_engine"],
        pairs=data["cases"],
        pair_changes=data["pair_changes"],
        clean=group(rows[::2]),
        conflict=group(rows[1::2]),
        **group(rows),
    )


def local(root, feature):
    root, feature = canonical(root), slug(feature)
    project = key(root)
    path = KIT / "evidence" / project / feature
    counts = Counter()
    incomplete = gaps = total = 0
    if path.exists() or path.is_symlink():
        folder = safe(KIT, "evidence/" + project + "/" + feature, directory=True)
        for item in sorted(folder.iterdir()):
            if item.name.startswith("."):
                continue
            require(
                re.fullmatch(RUN, item.name) and item.is_dir() and not item.is_symlink(),
                "Invalid evidence directory.",
            )
            total += 1
            if not (item / "seal.json").is_file():
                gaps += 1
                incomplete += 1
                continue
            row, _ = audit(item)
            require(
                row["project"] == project
                and row["feature"] == feature
                and row["run"] == item.name
                and row["format"] == "iceblock-review/1",
                "Unrelated review in project history.",
            )
            recheck(row, item)
            counts[row["outcome"]] += 1
            incomplete += int(not row["complete"])
    return dict(
        source="project_history",
        project=project,
        feature=feature,
        attempts=total,
        outcomes=dict(counts),
        incomplete=incomplete,
        unsealed=gaps,
        successful=None,
        false_passes=None,
        false_alarms=None,
        missed_defects=None,
        tokens=None,
        tokens_per_success=None,
        correct_decisions=None,
        note="Historical counts only. Independent labels and agent token measurements are unavailable.",
    )


def external(path):
    return read(path.parent.resolve(strict=True), path.name, 8 * 1024 * 1024)


def usage(r):
    incoming, outgoing = r["input_tokens"], r["output_tokens"]
    if incoming is None and outgoing is None:
        return None
    require(
        all(type(v) is int and 0 <= v <= 10**12 for v in (incoming, outgoing)), "Invalid token count."
    )
    return incoming + outgoing


def ledger(file, code, actual):
    labels = external(file)
    require(sha256(labels).hexdigest() == code, "Expected-answer digest does not match.")
    study, observed = parse(labels), parse(external(actual))
    fields(study, "format", "cases")
    fields(observed, "format", "model", "tokenizer", "rows")
    require(
        study["format"] == "iceblock-labels/1"
        and observed["format"] == "iceblock-observations/1"
        and type(study["cases"]) is list
        and type(observed["rows"]) is list,
        "Unsupported trial format.",
    )
    plan, measured = {}, {}
    for row in study["cases"]:
        fields(row, "id", "outcome", "witness")
        name = slug(row["id"])
        require(name not in plan and row["outcome"] in VALID, "Duplicate or unknown case.")
        plan[name] = row
    for row in observed["rows"]:
        fields(row, "id", "outcome", "witness", "input_tokens", "output_tokens", "evidence", "complete")
        name = slug(row["id"])
        require(
            name in plan
            and name not in measured
            and type(row["evidence"]) is bool
            and type(row["complete"]) is bool
            and (row["outcome"] is None or row["outcome"] in VALID),
            "Unplanned, repeated or invalid observation.",
        )
        measured[name] = row
    rows = []
    for name, answer in plan.items():
        got = measured.get(name)
        rows.append(
            dict(
                expected=answer["outcome"],
                actual=got["outcome"] if got else None,
                complete=got["complete"] if got else False,
                evidence=got["evidence"] if got else False,
                matches=same(answer["witness"], got["witness"]) if got else False,
                tokens=usage(got) if got else None,
                missing=got is None,
            )
        )
    return dict(
        source="supplied_trials",
        labels_sha256=code,
        observations_digest=digest(observed),
        model=label(observed["model"], 128),
        tokenizer=label(observed["tokenizer"], 128),
        **tally(rows),
    )


def configure(p):
    p.add_argument("root", type=Path, nargs="?")
    p.add_argument("--feature")
    p.add_argument("--run", help="Audit a regression run")
    p.add_argument("--seal")
    p.add_argument("--labels", type=Path, help="Independent labeled plan")
    p.add_argument("--sha256", help="Expected SHA-256 of the raw label file")
    p.add_argument("--trials", type=Path, help="Measured observations from one model and tokenizer")
    p.add_argument("--json", action="store_true")


def calculate(args):
    keys = {
        name
        for name in ("root", "feature", "run", "seal", "labels", "sha256", "trials")
        if getattr(args, name) is not None
    }
    if keys == {"root", "feature"}:
        return local(args.root, args.feature)
    if keys == {"run", "seal"}:
        return benchmark(args.run, args.seal)
    if keys == {"labels", "sha256", "trials"}:
        return ledger(args.labels, args.sha256, args.trials)
    require(False, "Choose one source with its matching arguments. See iceblock metrics --help.")


def brief(r):
    if r["source"] == "project_history":
        return f"{r['attempts']} reviews | {r['incomplete']} incomplete | {r['outcomes']}\n{r['note']}"
    lines = [
        f"{r['correct_decisions']}/{r['attempts']} correct decisions | {r['successful']} resolved and complete | "
        f"{r['incomplete']} incomplete",
        f"{r['false_passes']} false passes | {r['false_alarms']} false alarms | "
        f"{r['missed_defects']} missed defects | {r['unsubstantiated_defects']} unsubstantiated detections",
    ]
    if r["source"] == "deterministic":
        lines.append(
            f"{r['pairs']} pairs | {r['pair_changes']} differences | {r['marker_exposures']} marker exposures | no model calls"
        )
        if not r["current_engine"]:
            lines.append("Historical engine. Rerun the benchmark to measure this installation.")
    else:
        lines.append("Model tokens per resolved success  " + str(r["tokens_per_success"]))
    return "\n".join(lines)
