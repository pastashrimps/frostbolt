"""Resolve only names at discovery time. Return details for a single approved binding."""

from engine.evidence import encode, require, slug
from engine.registry import KIT, approved, key, read_index, safe
from . import procedure


def exists(path):
    return path.exists() or path.is_symlink()


def explore(root, feature=None, guide=False):
    project = key(root)
    index = read_index(root)
    base = KIT / "procedures" / project
    if feature is None:
        require(not guide, "A guide requires an exact feature.")
        ids = set(index)
        if exists(base):
            folder = safe(KIT, "procedures/" + project, directory=True)
            for item in folder.iterdir():
                if item.name.startswith("."):
                    continue
                require(not item.is_symlink() and item.is_dir(), "Untrusted procedure directory.")
                if exists(item / "current.json"):
                    ids.add(slug(item.name))
        return dict(project=project, features=sorted(ids))
    selected = None
    if exists(base / feature):
        selected = procedure.snapshot(root, feature)
        claim = selected.claim
    elif feature in index:
        claim, _ = approved(root, feature)
    else:
        return dict(
            project=project,
            feature=feature,
            outcome="UNTESTED",
            reason="No reviewed feature. Use trusted project tests and state the remaining gap.",
        )
    out = dict(
        project=project,
        feature=feature,
        native=selected is not None,
        checked=claim is not None,
        commit=selected.commit if selected else procedure.commit_id(root),
        revision=selected.revision if selected else claim.binding,
    )
    if guide:
        require(claim is not None, "No approved guide.")
        out["guide"] = claim.guide
    if claim:
        data = claim.claim.data
        out.update(
            behavior=data["behavior"], driver=claim.driver["kind"], examples=len(data["examples"])
        )
        for name in ("requirement", "standards", "exclusions", "domain"):
            if guide or len(encode(data[name])) <= 1536:
                out[name] = data[name]
            else:
                out.setdefault("truncated", []).append(name)
    return out
