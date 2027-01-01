"""Read-only Python source observations for private Iceblock procedures.

Parse the complete module. Never import, evaluate or rewrite the subject. Recognition
is intentionally narrow: finding forbidden syntax is a counterexample, whereas an
unknown effect, ambiguous binding or unsupported construct is a gap.
"""
from __future__ import annotations

import ast
import keyword
import re


class Gap(Exception):
    pass


def require(ok, why):
    if not ok:
        raise Gap(why)


def module(text):
    require(isinstance(text, str) and text.strip(), "The Python source is empty or unavailable.")
    require(len(text.encode()) <= 131072, "The module exceeds the source analysis budget.")
    tree = ast.parse(text.removeprefix("\ufeff"), filename="<frozen module>")
    require(sum(1 for _ in ast.walk(tree)) <= 12000, "Too many syntax nodes for a closed source check.")
    # ast.parse can accept trees with illegal 'return', 'break', duplicate parameters, etc.
    # Compile only for Python's binding and syntax checks. No bytecode is executed.
    compile(tree, "<frozen module>", "exec", dont_inherit=True, optimize=0)
    return tree


def doc(node):
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and type(node.value.value) is str


def interface(tree, spec):
    """Exact public name, synchronous call shape and optional single-definition constraint."""
    definitions = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    matching = [n for n in definitions if n.name == spec["name"]]
    if len(matching) != 1:
        return False
    fn = matching[0]
    if spec.get("single") and sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in ast.walk(tree)) != 1:
        return False
    if not isinstance(fn, ast.FunctionDef) or any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in ast.walk(fn)):
        return False
    require(not fn.decorator_list and not getattr(fn, "type_params", []),
            "A decorator or generic may change the public interface.")
    require(all(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) or doc(n) for n in tree.body),
            "Additional module setup may rebind the function.")
    args = fn.args
    return (not args.posonlyargs and not args.kwonlyargs and not args.vararg and not args.kwarg
            and not args.defaults and [a.arg for a in args.args] == spec["parameters"])


READ_WRITE = {"print", "open", "input", "breakpoint"}
DYNAMIC = {"exec", "eval", "compile", "getattr", "globals", "locals", "vars", "setattr", "delattr"}
SAFE = {"abs", "min", "max", "int", "bool", "len", "sum", "round", "str", "float", "divmod", "all", "any", "sorted"}
TYPES = {"int", "bool", "str", "float"}
EXPRESSIONS = (
    ast.Name, ast.Load, ast.Constant, ast.BinOp, ast.UnaryOp, ast.Compare, ast.BoolOp, ast.IfExp,
    ast.Call, ast.Tuple, ast.List, ast.Subscript, ast.Slice, ast.Add, ast.Sub, ast.Mult, ast.Mod,
    ast.Div, ast.FloorDiv, ast.Pow, ast.UAdd, ast.USub, ast.Not, ast.And, ast.Or,
    ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq, ast.Is, ast.IsNot,
)


def bindings(tree):
    bound = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        if isinstance(node, ast.arg):
            bound.add(node.arg)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            bound.add(node.id)
        if isinstance(node, ast.alias):
            bound.add(node.asname or node.name.split(".")[0])
    return bound


def statement_import(tree, bound):
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            return True
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "__import__" and "__import__" not in bound:
            return True
    return False


def effects(tree, op):
    bound = bindings(tree)
    nodes = list(ast.walk(tree))
    if op == "imports":
        if statement_import(tree, bound):
            return False
        require(not any(isinstance(n, ast.Name) and n.id in DYNAMIC | {"__import__", "__builtins__", "importlib"}
                        or isinstance(n, ast.Attribute) and (n.attr.startswith("__") or n.attr == "import_module")
                        for n in nodes), "Dynamic imports or reflection need a separate check.")
        return True
    # A direct forbidden call anywhere in a closed module contradicts the explicit
    # source constraint. Unsupported libraries and indirect calls remain unresolved.
    if op in {"io", "pure"} and not any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in nodes):
        for node in nodes:
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in READ_WRITE and node.func.id not in bound):
                return False
    if op == "pure" and any(isinstance(n, (ast.Global, ast.Nonlocal)) for n in nodes):
        require(False, "Global or nonlocal state needs an effect review.")
    require(not statement_import(tree, bound), "The closed-module check cannot establish effects of imported code.")
    require(not bound.intersection(SAFE | TYPES | DYNAMIC | READ_WRITE), "A builtin name is shadowed.")
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    names = {n.name for n in funcs}
    require(funcs and len(names) == len(funcs) and all(n in funcs or doc(n) for n in tree.body),
            "Only independent function definitions and documentation are supported.")
    for fn in funcs:
        args = fn.args
        require(not fn.decorator_list and not getattr(fn, "type_params", []) and not args.kw_defaults
                and not args.defaults and not args.vararg and not args.kwarg,
                "Decorators, default values or dynamic arguments require a separate check.")
        params = args.posonlyargs + args.args
        annotations = [fn.returns] + [a.annotation for a in params]
        annotations.extend(n.annotation for n in ast.walk(fn) if isinstance(n, ast.AnnAssign))
        require(all(x is None or isinstance(x, ast.Name) and x.id in TYPES for x in annotations),
                "An annotation is outside the supported primitive types.")
        local = {a.arg for a in params}
        local.update(n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
        require(not local.intersection(names), "A function name is rebound.")
        local_ints = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        local_ints.difference_update(a.arg for a in params)
        for stmt in ast.walk(fn):
            if isinstance(stmt, (ast.Assign, ast.AnnAssign)) and not (
                    isinstance(stmt.value, ast.Constant) and type(stmt.value.value) is int):
                for target in stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]:
                    if isinstance(target, ast.Name):
                        local_ints.discard(target.id)
        for n in ast.walk(fn):
            if n is fn or isinstance(n, (ast.arguments, ast.arg, ast.If, ast.Return, ast.Pass)) or doc(n):
                continue
            if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                targets = n.targets if isinstance(n, ast.Assign) else [n.target]
                require(all(isinstance(x, ast.Name) for x in targets), "An assignment may mutate a shared object.")
                # Augmentation can mutate an input list even if the target is a name.
                require(not isinstance(n, ast.AugAssign) or op != "pure" or n.target.id in local_ints,
                        "An in-place operation may mutate an argument.")
                continue
            if isinstance(n, ast.Store):
                continue
            require(isinstance(n, EXPRESSIONS), "The source uses effects or syntax outside the closed function subset.")
            if isinstance(n, ast.Call):
                require(isinstance(n.func, ast.Name) and n.func.id in SAFE | names and not n.keywords,
                        "Indirect or unknown calls need a separate check.")
            if isinstance(n, ast.Name):
                require(n.id in local | names | SAFE | TYPES and not n.id.startswith("__"),
                        "An external or dynamic name needs a separate check.")
    return True


LABELS = {
    "interface": "Check the declared synchronous Python signature",
    "pure": "Check for a closed, side-effect-free function body on ordinary built-in inputs",
    "imports": "Check for imports, including nested import statements",
    "io": "Check that the Python module has no input or output operations",
}


def measure(row, body):
    try:
        spec = row["inspect"]
        op = spec["op"]
        require(op in LABELS, "Unsupported source check.")
        tree = module(body)
        value = interface(tree, spec) if op == "interface" else effects(tree, op)
        return {"value": bool(value)}
    except Gap as exc:
        return {"gap": str(exc)}
    except (ValueError, TypeError, SyntaxError, OverflowError, RecursionError, MemoryError, UnicodeError, KeyError):
        return {"gap": "The complete module could not be parsed and checked."}


def fixture(row, good):
    """Trusted inert calibration text. Use the same observer as for the subject."""
    spec = row["inspect"]
    op = spec["op"]
    if op == "interface":
        names = [spec["name"], *spec["parameters"]]
        require(len(names) <= 17 and all(isinstance(n, str) and re.fullmatch(r"[a-zA-Z_]\w{0,99}", n, re.ASCII)
                and not keyword.iskeyword(n) for n in names), "Unsupported identifier in interface.")
        return ("def " if good else "async def ") + spec["name"] + "(" + ", ".join(spec["parameters"]) + "):\n    return 1\n"
    if not good:
        if op == "imports":
            return "def check(value):\n    import math\n    return value\n"
        return "def check(value):\n    print(value)\n    return value\n"
    return "def check(value):\n    return max(0, value - 1)\n"


def observe(row, body):
    for expected in (True, False):
        if measure(row, fixture(row, expected)) != {"value": expected}:
            return {"gap": "A source check control did not produce its known answer."}
    return measure(row, body)
