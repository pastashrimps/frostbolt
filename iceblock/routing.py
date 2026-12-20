"""Only an explicitly selected, current feature can supply instructions."""

from engine.evidence import slug
from engine.registry import KIT, approved, read_index


def select(root, feature=None, kit=KIT):
    if feature is not None:
        slug(feature)
    entries = read_index(root, kit)
    if not entries or (feature is not None and feature not in entries):
        return {"route": "native", "reason": "No approved match. Use this target's own checks."}
    if feature is None:
        return {"route": "index", "features": {k: entry["behavior"] for k, entry in entries.items()}}
    snap, identity = approved(root, feature, kit)
    return {"route": "feature", "id": feature, "guide": snap.guide, "identity": identity}
