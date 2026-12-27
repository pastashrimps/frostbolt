"""Use Iceblock's own evidence API, never an agent-supplied pass/fail field."""

import json
import os
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from checkout import require, sha
from contract import digest
from inventory import tree

ICE = Path(__file__).resolve().parents[2] / "iceblock/bin/iceblock"


def gap(reason, label="INCONCLUSIVE"):
    return {"outcome": label, "complete": False, "reason": reason}


def audit(root, feature, start, run, seal):
    if not feature:
        require(not (run or seal), "A receipt needs the feature from the approved plan.")
        return gap("No mapped feature. Report native checks separately.", "UNTESTED")
    if not run and not seal:
        return gap("No current Iceblock receipt. Report the evidence gap.", "UNTESTED")
    require(
        run
        and seal
        and re.fullmatch(r"\d{8}T\d{6}\.\d{6}Z-[a-f0-9]{16}", run)
        and re.fullmatch(r"[a-f0-9]{64}", seal),
        "Expected a complete Iceblock run ID and seal.",
    )
    timestamp = datetime.strptime(run.split("-")[0], "%Y%m%dT%H%M%S.%fZ").replace(tzinfo=UTC)
    if timestamp < datetime.fromisoformat(start):
        return gap("The receipt predates this independent review.")
    if not ICE.is_file():
        return gap("The Iceblock evidence command is unavailable.")
    try:
        result = subprocess.run(
            [
                str(ICE),
                "evidence",
                str(root),
                "--feature",
                feature,
                "--run",
                run,
                "--seal",
                seal,
                "--json",
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=120,
            check=False,
        )
        info = json.loads(result.stdout)
        if (
            not isinstance(info, dict)
            or info.get("feature") != feature
            or info.get("run") != run
            or info.get("seal_sha256") != seal
            or info.get("project") != sha(os.fsencode(root))
        ):
            return gap("Receipt did not validate for this checkout, feature, run and seal.")
        verdict = info.get("outcome")
        expected = {"TESTED": 0, "VIOLATION": 1, "INCONCLUSIVE": 2, "UNTESTED": 2}
        if verdict not in expected or expected[verdict] != result.returncode:
            return gap("Unsupported or inconsistent finite check.")
        if verdict in ("TESTED", "VIOLATION") and info.get("current") is not True:
            return gap("Evidence is stale or could not be matched.")
        if verdict == "TESTED" and info.get("complete") is not True:
            return gap("Required evidence is incomplete.")
        keep = (
            "outcome",
            "complete",
            "current",
            "run",
            "seal_sha256",
            "feature",
            "coverage",
            "controls",
            "native",
            "revision",
            "reason",
            "witness",
            "truncated",
            "witness_id",
        )
        retained = {k: info[k] for k in keep if k in info}
        folder = ICE.resolve().parents[1] / "evidence" / info["project"] / feature / run
        inventory = tree(folder)
        archive = json.loads((folder / "report.json").read_bytes())
        refs = {str(folder): digest(inventory)}
        if "check" in archive:
            child = archive["check"]["receipt"]
            require(
                re.fullmatch(
                    "runs/"
                    + info["project"]
                    + "/"
                    + feature
                    + r"/[0-9]{8}T[0-9]{6}\.[0-9]{6}Z-[a-f0-9]{10}",
                    child,
                ),
                "Wrong checker location.",
            )
            path = ICE.resolve().parents[1] / child
            refs[str(path)] = digest(tree(path))
        retained["evidence"] = refs
        return retained
    except (ValueError, OSError, subprocess.SubprocessError, TypeError):
        return gap("Could not independently read Iceblock evidence.")
