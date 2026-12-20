"""Bounded symbolic execution of small counting functions. All policy belongs to the caller."""

from dataclasses import dataclass, field
import z3
from .integer_program import Inconclusive, Items, Program, integer


@dataclass(frozen=True)
class Scope:
    project: str
    claim: str
    reference: str
    lower: int
    upper: int
    max_paths: int = 512
    max_unroll: int = 4096
    timeout_ms: int = 3000


@dataclass(frozen=True)
class Path:
    inputs: dict
    requires: tuple
    expected: dict
    ceilings: dict = field(default_factory=dict)
    example: dict | None = None  # optional known reachable assignment for this length


@dataclass(frozen=True)
class Result:
    scope: Scope
    paths: int
    samples: int
    candidate: dict | None


def _model(solver):
    answer = solver.check()
    if answer == z3.unknown:
        raise Inconclusive(f"Z3 could not decide the query ({solver.reason_unknown()}).")
    if answer == z3.unsat:
        return None
    if answer != z3.sat:
        raise Inconclusive("Missing solver answer.")
    return solver.model()


def _execute(scope, function, symbols, build, concrete):
    if not all(type(s) is str and s.strip() for s in (scope.project, scope.claim, scope.reference)):
        raise Inconclusive("Supply this project's name, claim and independent reference.")
    limits = (scope.lower, scope.upper, scope.max_unroll, scope.max_paths, scope.timeout_ms)
    if (
        not all(type(v) is int for v in limits)
        or not 0 <= scope.lower <= scope.upper
        or scope.upper > scope.max_unroll
        or scope.upper - scope.lower + 1 > scope.max_paths
        or scope.timeout_ms <= 0
    ):
        raise Inconclusive("Invalid or oversized scope. No partial range can pass.")
    if (
        not isinstance(symbols, (tuple, list))
        or len(set(symbols)) != len(symbols)
        or not all(type(k) is str and k.isidentifier() for k in symbols)
    ):
        raise Inconclusive("Provide unique symbol names.")
    program = Program(function)
    ctx = z3.Context()  # never share a solver, symbols or cached verdict across profiles
    samples = 0
    for paths, n in enumerate(range(scope.lower, scope.upper + 1), start=1):
        values = {key: z3.Int(key, ctx) for key in symbols}
        query = build(n, values.copy())
        solver = z3.Solver(ctx=ctx)
        solver.set(timeout=scope.timeout_ms)
        solver.add(*query.requires)
        sample = _model(solver)
        if sample is None:
            raise Inconclusive(f"Unreachable input length {n}. Check the assumptions.")
        if query.example is not None:
            if set(query.example) != set(values) or any(
                type(v) is not int for v in query.example.values()
            ):
                raise Inconclusive("Incomplete reference assignment.")
            solver.push()
            solver.add(*(values[k] == v for k, v in query.example.items()))
            sample = _model(solver)
            solver.pop()
            if sample is None:
                raise Inconclusive(f"The reference example is excluded at length {n}.")

        def term(x):
            x = integer(x)
            return z3.IntVal(x, ctx) if type(x) is int else x

        def validate_lengths(x):
            if isinstance(x, Items):
                lengths.append(term(x.size))
            elif type(x) is dict:
                for child in x.values():
                    validate_lengths(child)
            elif x is not None:
                integer(x)

        lengths = []
        validate_lengths(query.inputs)
        if lengths:
            solver.push()
            solver.add(z3.Or(*(size < 0 for size in lengths)))
            if _model(solver) is not None:
                raise Inconclusive("A sequence length may be negative.")
            solver.pop()

        output = program.run(query.inputs, n)
        if not query.expected or not set(query.expected).union(query.ceilings) <= set(output):
            raise Inconclusive("No expected fields or a requested field is missing.")
        # Arithmetic equality is exact. Simplification uses no domain assumptions.
        bad = [term(output[k]) != term(v) for k, v in query.expected.items()]
        bad.extend(term(output[k]) > term(v) for k, v in query.ceilings.items())

        def compare(model):
            def number(value):
                return model.eval(term(value), model_completion=True).as_long()

            assignment = {k: number(v) for k, v in values.items()}
            predicted = {k: number(v) for k, v in output.items()}
            measured = concrete(n, assignment.copy())
            if (
                type(measured) is not dict
                or any(type(v) is not int for v in measured.values())
                or predicted != measured
            ):
                raise Inconclusive(f"The translation disagrees with concrete execution at length {n}.")
            return dict(
                length=n,
                values=assignment,
                observed=measured,
                expected={k: number(v) for k, v in query.expected.items()},
            )

        compare(sample)
        samples += 1
        solver.add(z3.simplify(z3.Or(*bad), som=True))
        witness = _model(solver)
        if witness is not None:
            return Result(scope, paths, samples + 1, compare(witness))
    return Result(scope, paths, samples, None)


def check(scope, function, symbols, build, concrete):
    """Return all checked paths or the first candidate. Replay before assigning blame."""
    try:
        return _execute(scope, function, symbols, build, concrete)
    except Inconclusive:
        raise
    except Exception as exc:
        raise Inconclusive(f"Adapter or profile error ({type(exc).__name__}).") from exc
