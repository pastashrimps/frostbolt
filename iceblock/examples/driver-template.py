"""Complete observe for this feature. Iceblock runs this trusted adapter once per fresh attempt."""

import json
from pathlib import Path
import sys


def observe(root, specimen, given):
    # Connect the input to the public interface. Return only an observed JSON value.
    # Keep expected values, control labels and decisions out of this function.
    raise NotImplementedError


if __name__ == "__main__":
    root, specimen = Path(sys.argv[1]), sys.argv[2]
    request = json.load(sys.stdin)
    rows = [
        {"id": row["id"], "value": observe(root, specimen, row["input"])} for row in request["probes"]
    ]
    print(json.dumps({"run": request["run"], "observations": rows}, allow_nan=False))
