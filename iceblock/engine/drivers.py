"""Run reviewed, trusted adapters. Isolation of state is not a security sandbox."""

from hashlib import sha256
import os
from pathlib import Path
import shutil
import platform
import signal
import subprocess
import sys
import tempfile
import time

from .evidence import Gap, encode, parse, require
from .registry import read, safe, write

NODE_PATHS = [
    Path.home()
    / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright",
    Path("/opt/homebrew/lib/node_modules/playwright"),
]


def runtime_path():
    return os.pathsep.join(
        dict.fromkeys(
            str(p)
            for p in (
                Path(sys.executable).parent,
                Path("/opt/homebrew/bin"),
                Path("/usr/local/bin"),
                Path("/usr/bin"),
                Path("/bin"),
                Path("/usr/sbin"),
                Path("/sbin"),
                Path("/Applications/ChatGPT.app/Contents/Resources"),
            )
            if p.is_dir()
        )
    )


def browser_paths():
    candidates = [p for p in NODE_PATHS if (p / "package.json").is_file()]
    shells = sorted(
        (Path.home() / "Library/Caches/ms-playwright").glob(
            "chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell"
        )
    )
    require(candidates and shells, "Need Playwright and Chromium headless shell. See SETUP.md.")
    return str(candidates[0]), str(shells[-1])


def child_env(tmp):
    return dict(
        PATH=runtime_path(),
        LANG="en_US.UTF-8",
        LC_ALL="en_US.UTF-8",
        TZ="UTC",
        TMPDIR=str(tmp),
        TEMP=str(tmp),
        TMP=str(tmp),
        HOME=str(tmp),
        XDG_CACHE_HOME=str(tmp),
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONNOUSERSITE="1",
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        GIT_OPTIONAL_LOCKS="0",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_TERMINAL_PROMPT="0",
        HYPOTHESIS_STORAGE_DIRECTORY=str(tmp / "hypothesis"),
    )


def run_process(command, data, tmp, timeout):
    # Never execute text from the project, the guide or a generated message as shell code.
    with (
        tempfile.TemporaryFile(dir=tmp) as out,
        tempfile.TemporaryFile(dir=tmp) as err,
        tempfile.TemporaryFile(dir=tmp) as inp,
    ):
        inp.write(data)
        inp.seek(0)
        proc = subprocess.Popen(
            command,
            stdin=inp,
            stdout=out,
            stderr=err,
            cwd=tmp,
            env=child_env(tmp),
            start_new_session=True,
            close_fds=True,
            umask=0o077,
        )
        try:
            deadline = time.monotonic() + timeout
            while True:
                require(
                    max(os.fstat(x.fileno()).st_size for x in (out, err)) <= 2 * 1024 * 1024,
                    "Oversized driver output.",
                )
                if proc.poll() is not None:
                    break
                require(time.monotonic() < deadline, "Driver timed out.")
                try:
                    proc.wait(timeout=min(0.05, max(0, deadline - time.monotonic())))
                except subprocess.TimeoutExpired:
                    pass
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait(timeout=5)
        err.seek(0)
        log = err.read(2 * 1024 * 1024)
        require(
            proc.returncode == 0,
            f"Driver exited {proc.returncode}. Inspect prerequisites and adapter. Error digest {sha256(log).hexdigest()[:12]}.",
        )
        out.seek(0)
        return parse(out.read()), dict(
            exit=proc.returncode, stderr_bytes=len(log), stderr_sha256=sha256(log).hexdigest()
        )


def versions(snap):
    kind = snap.driver["kind"]
    tools = dict(
        host=platform.platform(), machine=platform.machine(), coordinator=platform.python_version()
    )
    if kind == "python":
        cmd = [snap.kit / ".venv/bin/python", "-IB", "-V"]
    else:
        node = shutil.which("node", path=runtime_path())
        require(node, "Missing Node runtime.")
        cmd = [node, "--version"]
    try:
        tools[kind if kind == "python" else "node"] = subprocess.check_output(
            cmd, env={"PATH": runtime_path()}, text=True, stderr=subprocess.DEVNULL, timeout=5
        ).strip()
    except (OSError, subprocess.SubprocessError):
        raise Gap("The selected runtime is unavailable.") from None
    if kind == "browser":
        module, executable = browser_paths()
        tools["playwright"] = parse(read(Path(module).resolve(), "package.json"))["version"]
        tools["chromium_build"] = Path(executable).parents[1].name
    return tools


def invoke(snap, specimen, request, artifact_dir=None):
    driver = snap.driver
    entry = safe(snap.folder, driver["entry"])
    kind = driver["kind"]
    args = [str(entry), str(snap.root), specimen]
    if kind == "python":
        python = snap.kit / ".venv/bin/python"
        require(python.is_file(), "Missing isolated Python environment.")
        cmd = [str(python), "-IB", *args]
    else:
        node = shutil.which("node", path=runtime_path())
        require(node, "Node runtime unavailable.")
        cmd = [node, *args]
        if kind == "browser":
            cmd = [node, str(snap.kit / "engine/browser.cjs"), *browser_paths(), *args]
    began = time.monotonic()
    area = safe(snap.kit, "scratch", directory=True, create=True)
    with tempfile.TemporaryDirectory(prefix="run-", dir=area) as folder:
        tmp = Path(folder)
        response, info = run_process(cmd, encode(request), tmp, driver["timeout"])
        info.update(runtime=str(cmd[0]), elapsed_ms=round((time.monotonic() - began) * 1000, 3))
        if kind == "browser":
            browser = parse(read(tmp, "browser.json", 16384))
            require(
                type(browser) is dict
                and browser.get("run") == request["run"]
                and browser.get("healthy") is True
                and type(browser.get("completed")) is int
                and browser["completed"] == len(request["probes"])
                and browser.get("closed") is True,
                "Incomplete browser run.",
            )
            info["browser"] = browser
            images = []
            for idx, probe in enumerate(request["probes"]):
                image = read(tmp, f"observation-{idx}.png", 4 * 1024 * 1024)
                require(image.startswith(b"\x89PNG\r\n\x1a\n"), "Missing screenshot.")
                receipt = dict(probe=probe["id"], sha256=sha256(image).hexdigest())
                if artifact_dir is not None:
                    name = request["run"] + f"-{idx}.png"
                    write(artifact_dir / name, image)
                    receipt["file"] = name
                images.append(receipt)
            info["screenshots"] = images
        return response, info
