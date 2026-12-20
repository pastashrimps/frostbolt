"""Finite, typed executable contracts. No target imports, predictions or model output."""

from dataclasses import dataclass
from hashlib import sha256
import json
import math
import re


class Gap(ValueError):
    """The evidence cannot decide this question."""


def require(test, message):
    if not test:
        raise Gap(message)


def obj(pairs):
    out = {}
    for name, value in pairs:
        require(name not in out, "Duplicate JSON key.")
        out[name] = value
    return out


def validate_value(value, depth=0):
    require(depth <= 20, "Value too deep.")
    if type(value) is list:
        for item in value:
            validate_value(item, depth + 1)
    elif type(value) is dict:
        for k, v in value.items():
            require(type(k) is str, "Invalid object key.")
            validate_value(k, depth + 1)
            validate_value(v, depth + 1)
    elif type(value) is float:
        require(math.isfinite(value), "Non-finite number.")
    elif type(value) is str:
        value.encode("utf-8")
    else:
        require(type(value) in (int, bool, type(None)), "Unsupported JSON value.")


def parse(raw):
    try:
        data = json.loads(raw, object_pairs_hook=obj)
        validate_value(data)
        return data
    except Gap:
        raise
    except (UnicodeError, ValueError, TypeError, OverflowError, RecursionError):
        raise Gap("Malformed JSON.") from None


def encode(value):
    validate_value(value)
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode("utf-8")


def digest(value):
    return sha256(encode(value)).hexdigest()


def same(a, b):
    return encode(a) == encode(b)


def fields(value, *keys):
    require(type(value) is dict and set(value) == set(keys), "Unexpected or missing fields.")


def label(value, size=256):
    require(
        type(value) is str and 0 < len(value.strip()) <= size and all(ord(c) >= 32 for c in value),
        "Missing or invalid text.",
    )
    return value


def slug(value):
    require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", label(value, 64)), "Invalid ID.")
    return value


TYPES = {
    "string": str,
    "integer": int,
    "boolean": bool,
    "object": dict,
    "array": list,
    "float": float,
    "null": type(None),
}


def type_spec(spec):
    if type(spec) is list:
        require(
            0 < len(spec) <= 128 and len({encode(x) for x in spec}) == len(spec),
            "Ambiguous output vocabulary.",
        )
    else:
        require(isinstance(spec, str) and spec in TYPES, "Unknown type.")


def conforms(value, spec):
    if type(spec) is list:
        return any(same(value, item) for item in spec)
    return type(value) is TYPES[spec]


@dataclass(frozen=True)
class Claim:
    """The enumerated examples are the full set of executable obligations for this claim."""

    data: dict

    def __post_init__(self):
        x = self.data
        validate_value(x)
        fields(
            x,
            "format",
            "feature",
            "version",
            "behavior",
            "requirement",
            "domain",
            "examples",
            "faults",
            "exclusions",
            "standards",
            "sources",
        )
        require(x["format"] == "riptide-claim/1", "Unsupported contract version.")
        slug(x["feature"])
        require(type(x["version"]) is int and x["version"] > 0, "Invalid review version.")
        label(x["behavior"], 160)
        rule = x["requirement"]
        fields(rule, "id", "text", "authority", "references")
        for name in ("id", "text", "authority"):
            label(rule[name], 2048)
        for values in (rule["references"], x["sources"], x["exclusions"]):
            require(type(values) is list and 0 < len(values) <= 100, "Missing scope or files.")
            require(len(set(label(v, 512) for v in values)) == len(values), "Repeated scope entry.")
        require(
            not set(rule["references"]).intersection(x["sources"]),
            "The implementation cannot be its own authority.",
        )
        require(type(x["standards"]) is list, "Invalid standards.")
        for entry in x["standards"]:
            fields(entry, "name", "edition", "provision", "applies_because")
            for val in entry.values():
                label(val, 512)
        domain = x["domain"]
        fields(domain, "input", "output", "limits")
        label(domain["limits"], 1024)
        type_spec(domain["input"])
        type_spec(domain["output"])
        rows = x["examples"]
        require(type(rows) is list and 1 <= len(rows) <= 500, "Empty or oversized domain.")
        identifiers, inputs = set(), set()
        for row in rows:
            fields(row, "id", "input", "expected")
            name = slug(row["id"])
            require(
                name not in identifiers and encode(row["input"]) not in inputs,
                "Repeated input or probe ID.",
            )
            identifiers.add(name)
            inputs.add(encode(row["input"]))
            require(
                conforms(row["input"], domain["input"]) and conforms(row["expected"], domain["output"]),
                "Out-of-domain example.",
            )
        require(
            type(x["faults"]) is dict and x["faults"] and set(x["faults"]) <= identifiers,
            "A named, discriminating control witness is required.",
        )
        for k, value in x["faults"].items():
            require(
                conforms(value, domain["output"]) and not same(value, self.expected[k]),
                "The negative control must differ on the declared probe.",
            )

    @property
    def expected(self):
        return {row["id"]: row["expected"] for row in self.data["examples"]}

    @property
    def probes(self):
        return [{k: row[k] for k in ("id", "input")} for row in self.data["examples"]]

    def observations(self, reply, run_id):
        fields(reply, "run", "observations")
        require(type(run_id) is str and run_id and reply["run"] == run_id, "Stale run ID.")
        rows = reply["observations"]
        require(type(rows) is list and len(rows) == len(self.probes), "Incomplete observations.")
        out = {}
        for probe, row in zip(self.probes, rows, strict=True):
            fields(row, "id", "value")
            require(row["id"] == probe["id"], "Wrong or repeated probe.")
            require(
                conforms(row["value"], self.data["domain"]["output"]),
                "Unexpected observation type or undeclared output vocabulary.",
            )
            out[row["id"]] = row["value"]
        return out


def compare(claim, first, second, *, selected=None):
    """Compare every named observation to a reviewed value, including apparent matches."""
    expected = claim.expected
    names = list(expected) if selected is None else selected
    if not names:
        return dict(outcome="UNTESTED", reason="No probes selected.", witnesses=[])
    require(
        type(names) is list
        and all(type(n) is str and n in expected for n in names)
        and len(names) == len(set(names)),
        "Invalid selection.",
    )
    for series in (first, second):
        require(type(series) is dict and set(series) == set(names), "Missing or foreign probe.")
        require(
            all(conforms(series[k], claim.data["domain"]["output"]) for k in names),
            "Unusable output type.",
        )
    require(same(first, second), "Unstable replay.")
    index = {row["id"]: row["input"] for row in claim.probes}
    witnesses = [
        dict(id=k, input=index[k], expected=expected[k], observed=first[k], replay=second[k])
        for k in names
        if not same(expected[k], first[k])
    ]
    return dict(
        outcome="VIOLATION" if witnesses else "TESTED",
        witnesses=witnesses,
        observed=len(names),
        obligations=len(expected),
        missing=[k for k in expected if k not in names],
    )


def exit_code(outcome):
    return {"VIOLATION": 1, "TESTED": 0, "VERIFIED": 0, "INCONCLUSIVE": 2, "UNTESTED": 2}[outcome]
