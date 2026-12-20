"""Append-only-by-convention run archives with integrity checks and like-for-like timing."""

from datetime import datetime, timezone
from hashlib import sha256
import math
import secrets
from statistics import median

from .evidence import digest, parse, require, same, slug
from .registry import read, safe, write


def start(kit, project, feature):
    folder = safe(kit, f"runs/{slug(project)}/{slug(feature)}", directory=True, create=True)
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ") + "-" + secrets.token_hex(5)
    run = folder / name
    run.mkdir(mode=0o700)
    return run


def files(folder):
    out = {}
    for p in sorted(folder.iterdir()):
        if p.name == "seal.json":
            continue
        out[p.name] = sha256(read(folder, p.name, 32 * 1024 * 1024)).hexdigest()
    return out


def persist(folder, report):
    report["receipt"] = str(folder.relative_to(folder.parents[3]))
    write(folder / "report.json", report)
    seal = files(folder)
    write(folder / "seal.json", seal)
    report["seal_sha256"] = digest(seal)


def audit(folder):
    seal = parse(read(folder, "seal.json"))
    require(
        "report.json" in seal and same(files(folder), seal), "Evidence was modified or is incomplete."
    )
    result = parse(read(folder, "report.json", 32 * 1024 * 1024))
    require(result.get("receipt") == str(folder.relative_to(folder.parents[3])), "Wrong run location.")
    return result, digest(seal)


def distribution(values):
    require(
        values and all(type(x) in (int, float) and math.isfinite(x) and x >= 0 for x in values),
        "Missing or malformed timing data.",
    )
    values = sorted(values)
    return dict(
        n=len(values),
        median_ms=round(median(values), 3),
        p95_ms=round(values[math.ceil(0.95 * len(values)) - 1], 3),
    )


def timeline(kit, project, feature, limit=20):
    require(type(limit) is int and 1 <= limit <= 500, "Invalid history limit.")
    folder = safe(kit, f"runs/{slug(project)}/{slug(feature)}", directory=True)
    series, incomplete = [], []
    for p in sorted(folder.iterdir(), reverse=True):
        if not p.is_dir() or p.is_symlink():
            continue
        if not (p / "seal.json").exists() and not (p / "seal.json").is_symlink():
            incomplete.append(
                dict(run=p.name, outcome="INCONCLUSIVE", reason="Incomplete or missing seal.")
            )
            continue
        result, seal = audit(p)
        series.append(
            dict(
                run=p.name,
                utc=result["utc"],
                outcome=result["outcome"],
                identity=result.get(
                    "history_group", result.get("workload", result.get("identity", {}).get("identity"))
                ),
                repeats=result.get("repeats"),
                warmups=result.get("warmups"),
                elapsed_ms=result.get("elapsed_ms"),
                seal=seal,
            )
        )
        if len(series) == limit:
            break
    current = series[0]["identity"] if series else None
    times = [
        row["elapsed_ms"]
        for row in series
        if row["identity"] == current and row["outcome"] == "TESTED" and row["elapsed_ms"] is not None
    ]
    return dict(
        runs=series,
        incomplete=incomplete,
        same_workload=distribution(times) if times and current else None,
    )
