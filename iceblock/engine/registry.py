"""One exact-root registry. A checkout can neither install nor approve a verifier."""

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import os
from pathlib import Path
import secrets
import stat

from .evidence import Claim, digest, encode, fields, label, parse, require, same, slug

KIT = Path(__file__).resolve().parents[1]


def canonical(root):
    root = Path(root).expanduser().resolve(strict=True)
    require(root.is_dir(), "Expected a directory.")
    return root


def key(root):
    return sha256(str(canonical(root)).encode()).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


def safe(base, relative, *, directory=False, create=False):
    label(relative, 1024)
    parts = relative.split("/")
    require(
        all(part and part not in (".", "..") and "\\" not in part for part in parts),
        "Invalid relative path.",
    )
    path = base
    for index, part in enumerate(parts):
        path = path / part
        require(not path.is_symlink(), "Links in profile or monitored path are unsupported.")
        if directory or index < len(parts) - 1:
            if create:
                path.mkdir(mode=0o700, exist_ok=True)
            require(path.is_dir(), "Missing monitored directory.")
    return path


def read(base, relative, limit=262144):
    path = safe(base, relative)
    st = path.stat()
    require(stat.S_ISREG(st.st_mode) and 0 < st.st_size <= limit, "Missing, empty or oversized file.")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as f:
        content = f.read(limit + 1)
    require(len(content) == st.st_size, "File changed while being read.")
    return content


def fingerprint(base, files):
    return {name: sha256(read(base, name, 32 * 1024 * 1024)).hexdigest() for name in files}


def write(path, value, *, replace=False):
    require(not path.is_symlink(), "Refusing linked output.")
    data = value if type(value) is bytes else encode(value) + b"\n"
    tmp = path.with_name(".tmp-" + secrets.token_hex(12))
    try:
        with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if replace:
            os.replace(tmp, path)
        else:
            os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def profile(root, feature, kit=KIT, *, create=False):
    return safe(kit, f"profiles/{key(root)}/{slug(feature)}", directory=True, create=create)


def check_driver(driver):
    fields(driver, "kind", "entry", "specimens", "timeout", "support", "policy")
    require(driver["kind"] in ("python", "node", "browser"), "Unrecognized driver.")
    require(driver["policy"] in ("reviewed", "tracked"), "Invalid source policy.")
    name = label(driver["entry"])
    require(
        name.startswith("assets/") and name.endswith(".py" if driver["kind"] == "python" else ".cjs"),
        "Require a local adapter under assets/.",
    )
    require(type(driver["timeout"]) is int and 1 <= driver["timeout"] <= 180, "Invalid deadline.")
    require(type(driver["support"]) is list and len(driver["support"]) <= 80, "Invalid support files.")
    for path in driver["support"]:
        label(path)
    fields(driver["specimens"], "good", "faulty", "subject")
    keys = [label(v, 128) for v in driver["specimens"].values()]
    require(len(set(keys)) == 3, "Use distinct specimen selectors.")


def read_index(root, kit=KIT):
    root = canonical(root)
    relative = "approvals/" + key(root)
    folder = kit / relative
    if not folder.exists() and not folder.is_symlink():
        return {}
    folder = safe(kit, relative, directory=True)
    if not (folder / "index.json").exists() and not (folder / "index.json").is_symlink():
        return {}
    block = parse(read(folder, "index.json", 32768))
    fields(block, "root", "features")
    require(block["root"] == str(root), "Checkout binding mismatch.")
    entries = block["features"]
    require(type(entries) is dict and 0 < len(entries) <= 100, "Invalid index.")
    for k, v in entries.items():
        slug(k)
        fields(v, "behavior", "review")
        label(v["behavior"], 160)
        require(
            len(label(v["review"], 64)) == 64 and all(x in "0123456789abcdef" for x in v["review"]),
            "Invalid review ID.",
        )
    return entries


@dataclass(frozen=True)
class Snapshot:
    root: Path
    kit: Path
    folder: Path
    claim: Claim
    driver: dict
    guide: str
    pins: dict
    source: dict

    @property
    def binding(self):
        return digest({"pins": self.pins, "source": self.source})


def snapshot(root, feature, kit=KIT):
    root, kit = canonical(root), canonical(kit)
    folder = profile(root, feature, kit)
    files = {
        k: read(folder, k, n)
        for k, n in (("claim.json", 262144), ("driver.json", 16384), ("guide.md", 12288))
    }
    guide = files["guide.md"].decode("utf-8").strip()
    require(guide, "Empty guide.")
    claim = Claim(parse(files["claim.json"]))
    require(claim.data["feature"] == feature, "Claim and feature disagree.")
    driver = parse(files["driver.json"])
    check_driver(driver)
    assets = safe(folder, "assets", directory=True)
    names = []
    for path in sorted(assets.rglob("*")):
        require(not path.is_symlink(), "Linked asset.")
        if path.is_file():
            names.append(path.relative_to(folder).as_posix())
    require(0 < len(names) <= 100 and driver["entry"] in names, "Missing or excessive driver assets.")
    code = ["verify-kit", "routing.py"] + [
        x.relative_to(kit).as_posix()
        for x in sorted((kit / "engine").iterdir())
        if x.suffix in (".py", ".cjs")
    ]
    pins = dict(
        root=str(root),
        feature=feature,
        version=claim.data["version"],
        rule=claim.data["requirement"]["id"],
        behavior=claim.data["behavior"],
        metadata={k: sha256(v).hexdigest() for k, v in files.items()},
        assets=fingerprint(folder, names),
        support=fingerprint(kit, driver["support"]),
        engine=fingerprint(kit, code),
        references=fingerprint(root, claim.data["requirement"]["references"]),
    )

    def objects(paths):
        stats = [safe(root, name).stat() for name in paths]
        return {(item.st_dev, item.st_ino) for item in stats}

    require(
        not objects(claim.data["sources"]).intersection(
            objects(claim.data["requirement"]["references"])
        ),
        "Source and independent reference resolve to the same file.",
    )
    source = fingerprint(root, claim.data["sources"])
    return Snapshot(root, kit, folder, claim, driver, guide, pins, source)


def record(root, feature, kit=KIT):
    entry = read_index(root, kit).get(slug(feature))
    require(entry is not None, "No approved profile for this root and feature.")
    review = entry["review"]
    receipt = parse(read(kit, f"approvals/{key(root)}/{review}.json"))
    fields(receipt, "pins", "source", "reviewer", "utc", "previous")
    require(
        digest(receipt) == review
        and entry["behavior"] == receipt["pins"]["behavior"]
        and receipt["pins"]["feature"] == feature
        and receipt["pins"]["root"] == str(canonical(root)),
        "Review receipt and index disagree.",
    )
    return review, receipt


def inspect(root, feature, kit=KIT):
    snap = snapshot(root, feature, kit)
    prior = None
    if feature in read_index(root, kit):
        _, prior = record(root, feature, kit)
    changed = [k for k in snap.pins if not prior or not same(snap.pins[k], prior["pins"].get(k))]
    return dict(
        directory=str(snap.folder),
        fingerprint=snap.binding,
        changed=changed,
        version=snap.pins["version"],
        previous_version=prior["pins"]["version"] if prior else None,
        source_changed=not prior or not same(snap.source, prior["source"]),
        reviewed_inputs=snap.pins,
        source=snap.source,
    )


def pin(root, feature, fingerprint_expected, reviewer, kit=KIT):
    """The operator explicitly supplies the independently reviewed fingerprint."""
    import fcntl

    folder = safe(kit, "approvals/" + key(root), directory=True, create=True)
    fd = os.open(folder / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        entries = read_index(root, kit)
        snap = snapshot(root, feature, kit)
        require(fingerprint_expected == snap.binding, "Review fingerprint mismatch. Nothing approved.")
        previous = None
        if feature in entries:
            previous, old = record(root, feature, kit)
            require(
                snap.pins["version"] > old["pins"]["version"], "Advance the claim version after review."
            )
        receipt = dict(
            pins=snap.pins,
            source=snap.source,
            reviewer=label(reviewer, 128),
            utc=utc(),
            previous=previous,
        )
        review = digest(receipt)
        write(folder / (review + ".json"), receipt)
        entries[feature] = dict(behavior=snap.pins["behavior"], review=review)
        index = dict(root=str(snap.root), features=entries)
        require(len(entries) <= 100 and len(encode(index)) < 32768, "Too many feature entries.")
        write(folder / "index.json", index, replace=True)
        return review
    finally:
        os.close(fd)


def approved(root, feature, kit=KIT):
    review, receipt = record(root, feature, kit)
    snap = snapshot(root, feature, kit)
    require(
        same(receipt["pins"], snap.pins),
        "Stale guide, rule, reference, driver or verifier. Review changed files before reuse.",
    )
    changed = not same(receipt["source"], snap.source)
    require(
        not changed or snap.driver["policy"] == "tracked",
        "Source changed since approval. Review scope.",
    )
    return snap, {
        "review": review,
        "reviewer": receipt["reviewer"],
        "version": snap.pins["version"],
        "source_changed_since_review": changed,
        "identity": snap.binding,
        "source": snap.source,
    }
