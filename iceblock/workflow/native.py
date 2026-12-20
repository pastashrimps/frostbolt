"""Run a reviewed project entry point in a disposable environment. This is not a sandbox."""

from hashlib import sha256
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time

from engine.drivers import child_env
from engine.evidence import fields, parse, require
from engine.registry import KIT, safe, write
from .procedure import command

LIMIT = 2 * 1024 * 1024


def counts(spec, stdout, stderr):
    text = (stdout + b"\n" + stderr).decode("utf-8")
    require(
        not re.search(r"^\s*(?:FAILED|ERROR|FAIL|Traceback)\b", text, re.M),
        "Native output contained a failure indicator.",
    )
    if spec["format"] == "counts":
        require(not stderr.strip(), "Unexpected error stream from the counts adapter.")
        data = parse(stdout)
        fields(data, "passed", "failed", "skipped")
        require(
            all(type(x) is int and 0 <= x <= 10000000 for x in data.values()),
            "Native counts must be nonnegative integers.",
        )
        require(data["failed"] == 0, "Native tests reported failures.")
        passed, skipped = data["passed"], data["skipped"]
    else:
        summaries = [
            re.search(
                r"(?:\A|\n)Ran ([0-9]+) tests? in [0-9]+(?:\.[0-9]+)?s\n+"
                r"OK(?: \(skipped=([0-9]+)\))?\n?\Z",
                line.decode("utf-8"),
            )
            for line in (stdout, stderr)
        ]
        found = [m for m in summaries if m is not None]
        require(
            len(found) == 1 and len(re.findall(r"^(?:OK\b|Ran )", text, re.M)) == 2,
            "Missing, conflicting or unrecognized native test summary.",
        )
        skipped = int(found[0][2] or 0)
        passed = int(found[0][1]) - skipped
    require(
        passed >= spec["min_passed"]
        and skipped <= spec["max_skipped"]
        and passed + skipped >= spec.get("min_total", spec["min_passed"]),
        "Native coverage below the reviewed floor or too many skips.",
    )
    return dict(passed=passed, skipped=skipped)


def execute(root, spec, folder):
    argv = command(root, spec)
    with tempfile.TemporaryDirectory(prefix="qa-", dir=safe(KIT, "scratch", directory=True)) as temp:
        env = child_env(Path(temp))
        env.update({k: v.replace("{scratch}", temp) for k, v in spec["env"].items()})
        with tempfile.TemporaryFile(dir=temp) as out, tempfile.TemporaryFile(dir=temp) as err:
            started = time.monotonic()
            proc = subprocess.Popen(
                argv,
                cwd=root,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                start_new_session=True,
                close_fds=True,
                umask=0o077,
            )
            try:
                while proc.poll() is None:
                    require(time.monotonic() - started < spec["timeout"], "Native test timed out.")
                    require(
                        max(os.fstat(f.fileno()).st_size for f in (out, err)) <= LIMIT,
                        "Native output exceeded the limit.",
                    )
                    try:
                        proc.wait(timeout=0.05)
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait(timeout=5)
            streams = []
            for label, channel in (("stdout", out), ("stderr", err)):
                channel.seek(0)
                raw = channel.read(LIMIT + 1)
                require(len(raw) <= LIMIT, "Native output exceeded the limit.")
                if raw:
                    write(folder / ("native." + label), raw)
                streams.append(raw)
            require(
                proc.returncode == 0,
                f"Native suite exited {proc.returncode}. Inspect the private logs.",
            )
            return dict(
                outcome="TESTED",
                exit=proc.returncode,
                elapsed_ms=round(1000 * (time.monotonic() - started), 3),
                logs={k: sha256(v).hexdigest() for k, v in zip(("stdout", "stderr"), streams)},
                **counts(spec, *streams),
            )
