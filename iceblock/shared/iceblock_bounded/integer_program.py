"""Small, fail-closed interpreter for integer counting functions on plain data."""

import ast
import builtins
from dataclasses import dataclass
import inspect
import operator
import textwrap

import z3


class Inconclusive(Exception):
    """No assurance can be issued for this query."""


@dataclass(frozen=True)
class Items:
    """A plain sequence. Its contents are deliberately unobservable."""

    size: object


def integer(x):
    if type(x) is int or z3.is_int(x):
        return x
    raise Inconclusive("Expected exact integer arithmetic.")


def reject(node):
    raise Inconclusive(f"Unsupported {type(node).__name__} in the counting function.")


class Program:
    """Translate a trusted Python function. Never evaluate arbitrary AST calls."""

    def __init__(self, fn):
        if not inspect.isfunction(fn) or fn.__closure__ or hasattr(fn, "__wrapped__"):
            raise Inconclusive("Expected a plain function with source.")
        source = textwrap.dedent(inspect.getsource(fn))
        nodes = ast.parse(source).body
        if len(nodes) != 1 or not isinstance(nodes[0], ast.FunctionDef):
            raise Inconclusive("Expected one function definition.")
        fn_ast = nodes[0]
        args = fn_ast.args
        if (
            fn_ast.decorator_list
            or fn_ast.name != fn.__name__
            or args.vararg
            or args.kwarg
            or args.kwonlyargs
            or args.defaults
            or args.posonlyargs
        ):
            raise Inconclusive("Unsupported signature or function binding.")
        self.params = [arg.arg for arg in args.args]
        self.code = fn_ast.body
        if isinstance(self.code[0], ast.Expr) and ast.get_docstring(fn_ast) is not None:
            self.code = self.code[1:]
        if not self.code or not isinstance(self.code[-1], ast.Return):
            raise Inconclusive("Expected a final return.")
        for node in ast.walk(fn_ast):
            if isinstance(node, ast.Call):
                if not isinstance(node.func, ast.Name) or node.func.id not in (
                    "len",
                    "sum",
                    "min",
                    "dict",
                ):
                    reject(node)
                name = node.func.id
                if name in fn.__code__.co_varnames or fn.__globals__.get(
                    name, fn.__builtins__.get(name)
                ) is not getattr(builtins, name):
                    raise Inconclusive("Shadowed builtin.")
            if isinstance(node, ast.GeneratorExp):
                if len(node.generators) != 1:
                    reject(node)
                loop = node.generators[0]
                if (
                    loop.ifs
                    or loop.is_async
                    or not isinstance(loop.target, ast.Name)
                    or not isinstance(node.elt, (ast.Name, ast.Constant))
                    or isinstance(node.elt, ast.Name)
                    and node.elt.id == loop.target.id
                ):
                    raise Inconclusive("Filtered, nested or item-dependent sums need a content model.")

    def run(self, inputs, length):
        if set(inputs) != set(self.params):
            raise Inconclusive("The model no longer matches the function inputs.")
        env = dict(inputs)

        def read(node):
            if isinstance(node, ast.Name) and node.id in env:
                return env[node.id]
            if isinstance(node, ast.Attribute):
                record = read(node.value)
                if type(record) is dict and node.attr in record:
                    return record[node.attr]
            if isinstance(node, ast.Constant):
                return integer(node.value)
            if isinstance(node, ast.BinOp):
                op = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}.get(
                    type(node.op)
                )
                if op:
                    return op(integer(read(node.left)), integer(read(node.right)))
            if isinstance(node, ast.IfExp):
                condition = read(node.test)
                if condition is None:
                    return read(node.orelse)
                if isinstance(condition, Items):
                    size = integer(condition.size)
                    if type(size) is int:
                        return read(node.body if size else node.orelse)
                    return z3.If(size != 0, integer(read(node.body)), integer(read(node.orelse)))
            if isinstance(node, ast.Call) and not node.keywords:
                name, args = node.func.id, node.args
                if name == "min" and len(args) == 2:
                    a, b = (integer(read(arg)) for arg in args)
                    if type(a) is type(b) is int:
                        return min(a, b)
                    return z3.If(a <= b, a, b)
                if name == "len" and len(args) == 1:
                    seq = read(args[0])
                    if isinstance(seq, Items):
                        return integer(seq.size)
                if name == "sum" and len(args) == 1 and isinstance(args[0], ast.GeneratorExp):
                    expr = args[0]
                    seq = read(expr.generators[0].iter)
                    if not isinstance(seq, Items) or type(seq.size) is not int or seq.size != length:
                        raise Inconclusive("Iteration requires the current enumerated length.")
                    # One addition per iteration. A symbolic summand stays symbolic.
                    term = integer(read(expr.elt))
                    result = 0
                    for _ in range(length):
                        result = result + term
                    return result
            reject(node)

        for stmt in self.code[:-1]:
            if (
                not isinstance(stmt, ast.Assign)
                or len(stmt.targets) != 1
                or not isinstance(stmt.targets[0], ast.Name)
            ):
                reject(stmt)
            env[stmt.targets[0].id] = read(stmt.value)
        result = self.code[-1].value
        if (
            not isinstance(result, ast.Call)
            or result.func.id != "dict"
            or result.args
            or not result.keywords
            or any(pair.arg is None for pair in result.keywords)
        ):
            raise Inconclusive("Expected an explicit dict of integer outputs.")
        return {pair.arg: integer(read(pair.value)) for pair in result.keywords}
