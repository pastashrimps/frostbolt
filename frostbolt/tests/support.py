"""Black-box test driver for the 0.6 public interface."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
HOME = Path(__file__).resolve().parents[1]


def private_copy(dst):
    for module in ("bin", "lib"):
        shutil.copytree(HOME / module, dst / "frostbolt" / module)
    for name in ("iceblock", "tdd", "altertime", "grill-with-docs", "diagnosing-bugs"):
        loc = dst / "skills" / name
        loc.mkdir(parents=True)
        (loc / "SKILL.md").write_text("Test guide")
    return dst / "frostbolt/bin/frostbolt"


class Trial(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.cli = private_copy(self.base)
        self.root = self.base / "checkout"
        self.root.mkdir()
        self.source = self.root / "feature.txt"
        self.source.write_text("original")

    def call(self, *args, reject=False, auth=None, root=None):
        p = subprocess.run(
            [self.cli, "--root", root or self.root, *args],
            input=json.dumps(auth or {}),
            cwd=self.base,
            capture_output=True,
            check=False,
            text=True,
            timeout=30,
        )
        self.assertEqual(p.returncode, 2 if reject else 0, p.stderr)
        result = json.loads(p.stderr if reject else p.stdout)
        if reject:
            self.assertTrue(result["hold"])
        return result

    def write(self, key, value):
        path = self.base / key
        path.write_text(json.dumps(value))
        return path

    def scope(self, **kwargs):
        scratch = self.base / "evidence"
        scratch.mkdir(exist_ok=True)
        return self.write(
            "scope.json",
            {
                "package": None,
                "protected": [],
                "scratch": str(scratch),
                "forbidden": ["upload"],
                "constraints": ["offline"],
                "changes": ["source/feature.txt"],
                "inputs": [],
                "policy": "Keep independent logs",
                "exceptions": [],
                **kwargs,
            },
        )

    def start(self, *flags, goal="One correction", scope=None, **kwargs):
        start = self.call(
            "begin",
            "--via",
            "chat",
            "--goal",
            goal,
            "--scope",
            scope or self.scope(),
            *flags,
            **kwargs,
        )
        self.sid = start["id"]
        self.auth = start["auth"]
        return start

    def act(self, verb, *args, **kwargs):
        return self.call(verb, self.sid, *args, auth=self.auth, **kwargs)

    def reserve(self, role, worker=None):
        job = self.act("claim")
        self.assertEqual(job["assignment"]["role"], role)
        self.auth["ticket"] = job["ticket"]
        self.job = job["job"]
        self.worker = worker or "agent-" + self.job[:12]
        return job["assignment"]

    def attach(self, *args, reject=False):
        return self.act(
            "launch", "--state", "attached", "--worker", self.worker, *args, reject=reject
        )

    def finish(self, *args, note="test observation", **kwargs):
        state = self.act("finish", "--worker", self.worker, "--note", note, *args, **kwargs)
        if "gate" in state:
            self.auth["gate"] = state["gate"]
        return state

    def claim(self, role, worker=None):
        work = self.reserve(role, worker)
        self.attach()
        return work

    def proposal(self, target="source/feature.txt", feature=None, **kwargs):
        for key, text in (
            ("plan", "Observe one specified public result"),
            ("oracle", "candidate"),
            ("procedure", "Read public value"),
        ):
            if not (self.base / key).exists():
                (self.base / key).write_text(text)
        return self.write(
            "proposal.json",
            {
                "plan": str(self.base / "plan"),
                "claims": [
                    {
                        "id": "public",
                        "behavior": "Emit the expected result",
                        "feature": feature,
                        "positive": "accepted value",
                        "negative": "old value",
                        "expectation": str(self.base / "oracle"),
                        "alternative": None,
                    }
                ],
                "checks": [
                    {
                        "id": "read",
                        "claim": "public",
                        "category": "behavior",
                        "required": True,
                        "procedure": str(self.base / "procedure"),
                        "target": target,
                        "dependencies": [],
                        "method": "bytes",
                    }
                ],
                "new_tests": {},
                **kwargs,
            },
        )

    def choose(self, action, *args, note="decision in this chat", **kwargs):
        state = self.act("decide", action, "--note", note, *args, **kwargs)
        if "gate" in state:
            self.auth["gate"] = state["gate"]
        return state

    def ready(self, *, proposal=None, **options):
        if self.start(**options)["phase"] == "catchup":
            self.claim("catchup")
            self.finish("--fact", "feature.txt")
        self.claim("research")
        self.finish("--proposal", proposal or self.proposal())
        self.claim("design")
        return self.finish("--counterexample", "A constant implementation returns old output")

    def direct(self, *, scope=None, proposal=None, worker=None):
        state = self.start(
            "--kind",
            "qa",
            "--proposal",
            proposal or self.proposal(),
            scope=scope or self.scope(changes=[]),
        )
        if state["phase"] == "catchup":
            self.claim("catchup")
            self.finish("--fact", "feature.txt")
        return self.claim("review", worker)

    def observe(self, *args, check="read", stage="candidate", **kwargs):
        return self.act("observe", "--stage", stage, "--check", check, *args, **kwargs)

    def build(self, **kwargs):
        self.ready(**kwargs)
        self.choose("approve")
        self.claim("build")

    def report(self, changes=None, **kwargs):
        path = "evidence/" + self.job + ".json"
        return self.write(
            path,
            {
                "assignment": self.job,
                "changes": changes or [],
                "limits": [],
                "skips": {},
                "explanations": {k: "Required public result" for k in changes or []},
                **kwargs,
            },
        )

    def review_report(self, **updates):
        return self.write(
            "evidence/" + self.job + ".json",
            {
                "assignment": self.job,
                "limits": [],
                "skips": {},
                "specification": {
                    "summary": "Public result checked",
                    "violations": [],
                    "suggestions": [],
                },
                "standards": {
                    "summary": "Diff and applicable rules reviewed",
                    "violations": [],
                    "suggestions": [],
                },
                "receipts": {},
                **updates,
            },
        )

    def review(self, **updates):
        self.observe()
        return self.finish("--report", self.review_report(**updates), note="ALL GOOD")

    def package(self):
        import os

        nested = self.base / "package" / "bin"
        nested.mkdir(parents=True, exist_ok=True)
        target = nested / "value"
        target.write_text("candidate")
        before = target.stat()
        self.direct(
            scope=self.scope(package=str(nested.parent), changes=[]),
            proposal=self.proposal(target="package/bin/value"),
        )

        def replace(value="decoyxxxx"):
            target.write_text(value)
            os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))

        return replace

    def transfer(self, **kwargs):
        return self.call(
            "transfer",
            self.sid,
            "--generation",
            str(self.auth["generation"]),
            "--via",
            "chat",
            "--owner-handoff",
            "--note",
            "explicit recovery only",
            **kwargs,
        )

    def incident(self, kind, event, *args, op="progress", cause="unavailable", note="host"):
        return self.act(
            "incident",
            "--operation",
            op,
            "--cause",
            cause,
            "--kind",
            kind,
            "--event",
            event,
            "--note",
            note,
            *args,
        )

    def external_proposal(self):
        p = self.proposal()
        spec = json.loads(p.read_text())
        check = spec["checks"][0]
        check["method"] = "external"
        self.write(
            "procedure",
            {
                "executable": str(Path(sys.executable).resolve()),
                "arguments": ["-IB", "@entry"],
                "stdin": None,
            },
        )
        return self.write("proposal.json", spec)

    def external(self, stage, *, actual=None, stdin=None):
        job = self.job
        run = self.base / "evidence" / (job + "-" + stage)
        run.mkdir()
        script = run / "entry"
        script.write_bytes((actual or self.source).read_bytes())
        cmd = [str(Path(sys.executable).resolve()), "-IB", str(script)]
        if stdin is not None:
            (run / "in").write_bytes(stdin)
        result = subprocess.run(cmd, input=stdin or b"", capture_output=True, check=False, cwd=run)
        (run / "out").write_bytes(result.stdout)
        (run / "err").write_bytes(result.stderr)
        return self.write(
            run / "execution.json",
            {
                "assignment": job,
                "stage": stage,
                "check": "read",
                "argv": cmd,
                "cwd": str(run),
                "exit": result.returncode,
                "loaded": [str(script)],
                "stdout": str(run / "out"),
                "stderr": str(run / "err"),
            },
        )
