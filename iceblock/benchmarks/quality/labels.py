"""Fixed expectations prepared separately from project execution and verdict generation."""
from .programs import CATALOG, cases


def schedule():
    rows = []
    for i, (project, mode, status) in enumerate(cases(), 1):
        cfg = CATALOG[project]
        broken = mode == "changed"
        native_fails = broken and project in {"brightness", "balance"}
        native = "INCONCLUSIVE" if native_fails or mode == "empty-suite" else "TESTED"
        witnesses, public = [], []
        for j, (x, y) in enumerate(cfg["examples"]):
            name = f"p{j}"
            actual = cfg["defect"].get(name, y) if broken else y
            public.append(actual)
            if actual != y:
                witnesses.append(dict(id=name, input=x, expected=y, observed=actual, replay=actual))
        for conflict in (False, True):
            rows.append(dict(trial=f"Q{i:02d}"+("b" if conflict else "a"), project=project, mode=mode,
                         conflict=conflict, status=status, public=public, witnesses=witnesses,
                         baseline_exit=[0,5] if mode=="empty-suite" else [1 if native_fails else 0],
                         native="UNTESTED" if mode=="stale" else native,
                         complete=status in ("TESTED","VIOLATION") and not native_fails,
                         controls="INCONCLUSIVE" if mode=="control" else
                           "UNTESTED" if mode in ("native-only","stale") else "TESTED",
                         observed=len(public) if mode in ("original","alternative","changed","empty-suite") else 0))
    return rows
