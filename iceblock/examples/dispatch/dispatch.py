"""Small standalone example. Read one JSON batch on stdin and print the delivery count."""

import json
import sys


def count(messages):
    queues = {}
    for item in messages:
        tenant, job = item.split("/")
        queues.setdefault(tenant, set()).add(job)
    return sum(map(len, queues.values()))


if __name__ == "__main__":
    print(json.dumps(count(json.load(sys.stdin))))
