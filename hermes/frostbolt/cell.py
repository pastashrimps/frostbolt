"""One isolated example or one property batch, no project directory. Entry point for the isolated function adapter."""

from __future__ import annotations
import ast
import builtins
import ctypes
import hashlib
import importlib.util
import json
import math
import os
import operator
from pathlib import Path
import re
import resource
import signal
import sys

PYTHON = "51504e3c551bf50ebff1f4d88aa68ec1a1cb8c742f9b8bd3baccd6c3991141b7"
QUICKJS = "4f731786fc22f985ff1a0b201797c5658fbde89cb5149dc66e7c28dd2971747c"
LIMIT = 512 * 1024
PURE = "abs all any bool chr dict divmod enumerate filter float frozenset int isinstance len list map max min ord pow range reversed round set slice sorted str sum tuple zip ValueError TypeError ZeroDivisionError IndexError KeyError Exception".split()
METHODS = set(
    """count find index lower upper strip lstrip rstrip casefold startswith endswith split rsplit splitlines join
replace capitalize title swapcase isupper islower isspace isalpha isdecimal isdigit isnumeric isalnum partition rpartition
removeprefix removesuffix append extend insert remove pop copy clear index reverse sort keys values items get setdefault
add discard union difference intersection issubset is_integer""".split()
)


class Unavailable(BaseException):
    pass


def require(ok, reason):
    if not ok:
        raise Unavailable(reason)


def pinned(path, want):
    with path.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == want, "Function runtime changed.")
    return path


def prepare(kind):
    require(sys.platform == "darwin", "Function isolation unavailable on this platform.")
    pinned(Path(sys.executable).resolve(), PYTHON)
    quick = None
    if kind == "js":
        root = Path(sys.executable).parent.parent
        path = pinned(root / "lib/python3.14/site-packages/_quickjs.abi3.so", QUICKJS)
        require(path.resolve() == path, "Unexpected JavaScript runtime path.")
        spec = importlib.util.spec_from_file_location("_quickjs", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        quick = module.Context()
        quick.set_memory_limit(48 * 1024 * 1024)
        quick.set_max_stack_size(512 * 1024)
        quick.set_time_limit(0.6)
    # The process has only its stdin/stdout/stderr pipes. Deny external access
    # before parsing or starting any subject. Fail closed on another host.
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    # The macOS runtime does not implement a usable RLIMIT_DATA.
    # Python input sizes and operations are bounded below. QuickJS also
    # enforces a per-context memory and evaluation limit.
    signal.alarm(3)
    lib = ctypes.CDLL("/usr/lib/libsandbox.dylib")
    err = ctypes.c_char_p()
    init = lib.sandbox_init
    init.argtypes = [ctypes.c_char_p, ctypes.c_uint64, ctypes.POINTER(ctypes.c_char_p)]
    init.restype = ctypes.c_int
    require(
        init(b"(version 1) (deny default (with no-log))", 0, ctypes.byref(err)) == 0,
        "The local process could not enter isolation.",
    )
    try:
        os.stat("/etc/hosts")
    except PermissionError:
        return quick
    raise Unavailable("Isolation check did not pass.")


# Darwin does not provide an enforceable per-process address-space limit here.
# Bound expansion *before* calling CPython's sequence and arithmetic operators.
# The guards use private names that cannot be referenced by accepted subjects.
class Guard:
    def __init__(self):
        self.steps = 24000
        self.bytes = 2_000_000

    def charge(self, amount=0):
        self.steps -= 1
        self.bytes -= amount
        require(self.steps >= 0 and self.bytes >= 0, "The example exceeded the isolated calculation budget.")

    def check(self, value):
        if type(value) is int:
            require(value.bit_length() <= 1024, "The number exceeds the isolated calculation budget.")
        elif type(value) in (str, bytes, tuple, list, dict, range, set, frozenset):
            require(len(value) <= 8192, "The sequence exceeds the isolated calculation budget.")
            self.charge(len(value) * (1 if type(value) is str else 8))
        else:
            self.charge()
        return value

    def call(self, fn, /, *args, **kwargs):
        self.charge()
        target = getattr(fn, "__self__", None)
        if type(target) is str and fn.__name__ == "replace" and len(args) >= 2 and type(args[1]) is str:
            require((1 + len(target)) * len(args[1]) <= 65536, "Use a shorter substitution.")
        if type(target) is str and fn.__name__ == "join" and len(args) == 1:
            size = 0
            pieces = []
            for x in self.iterate(args[0]):
                if not isinstance(x, str):
                    raise TypeError()
                size += len(target) + len(x)
                require(size <= 8192, "Joined text exceeds the example budget.")
                pieces.append(x)
            args = (pieces,)
        value = fn(*args, **kwargs)
        if type(target) in (list, dict, set):
            self.check(target)
        return self.check(value)

    def iterate(self, items):
        for item in items:
            self.charge()
            yield item

    def power(self, a, b, mod=None):
        require(type(b) in (float, int) and -63 <= b <= 63, "Only small powers are supported.")
        return self.check(pow(a, b, mod))

    def binary(self, op, a, b):
        self.charge()
        if op in ("Mult", "iMult"):
            for seq, n in ((a, b), (b, a)):
                if type(seq) in (str, bytes, list, tuple) and type(n) is int:
                    require(len(seq) * n <= 8192, "The repetition exceeds the example budget.")
        if op in ("Mod", "iMod"):
            require(type(a) not in (str, bytes), "Format strings need a project test.")
        if op in ("Pow", "iPow"):
            return self.power(a, b)
        if op in ("LShift", "iLShift"):
            require(type(b) is int and 0 <= b <= 63, "Only small shifts are supported.")
        target = {"Mult": "mul", "Div": "truediv", "BitOr": "or_", "BitAnd": "and_", "BitXor": "xor"}
        inplace = op.startswith("i")
        key = op[1:] if inplace else op
        name = target.get(key, key.lower())
        if inplace:
            name = "i" + name.rstrip("_")
        return self.check(getattr(operator, name)(a, b))


class Bound(ast.NodeTransformer):
    def hook(self, node, name, *args, keys=None):
        return ast.copy_location(
            ast.Call(func=ast.Name(id="__ice_" + name, ctx=ast.Load()), args=list(args), keywords=keys or []),
            node,
        )

    def visit_Call(self, node):
        self.generic_visit(node)
        return self.hook(node, "call", node.func, *node.args, keys=node.keywords)

    def visit_BinOp(self, node):
        self.generic_visit(node)
        return self.hook(node, "binary", ast.Constant(type(node.op).__name__), node.left, node.right)

    def visit_AugAssign(self, node):
        require(isinstance(node.target, ast.Name), "Complex in-place assignment needs a project test.")
        value = self.visit(node.value)
        expr = self.hook(
            node,
            "binary",
            ast.Constant("i" + type(node.op).__name__),
            ast.Name(id=node.target.id, ctx=ast.Load()),
            value,
        )
        return ast.copy_location(ast.Assign(targets=[node.target], value=expr), node)

    def visit_For(self, node):
        self.generic_visit(node)
        node.iter = self.hook(node.iter, "iter", node.iter)
        return node

    visit_comprehension = visit_For

    def visit_JoinedStr(self, node):
        self.generic_visit(node)
        return self.hook(node, "check", node)


def python_call(code, name, args):
    try:
        tree = ast.parse(code.removeprefix("\ufeff"))
    except (ValueError, SyntaxError):
        return {"defect": "The Python source did not parse."}
    require(len(list(ast.walk(tree))) <= 12000, "Function module is too complex for the isolated adapter.")
    names = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            require(
                not node.decorator_list
                and node.name not in names
                and not node.name.startswith("__")
                and not node.type_params,
                "Decorated, repeated or generic functions need a project test.",
            )
            names.add(node.name)
        elif (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            continue
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            require(
                node.value is not None
                and isinstance(node.value, (ast.Constant, ast.Dict, ast.Tuple, ast.List, ast.UnaryOp)),
                "Executable module setup needs a reviewed test.",
            )
        elif (
            isinstance(node, ast.If) and ast.unparse(node.test) == "__name__ == '__main__'" and not node.orelse
        ):
            continue
        else:
            raise Unavailable("Use a standalone Python function without imports or module setup.")
    for node in ast.walk(tree):
        require(
            not isinstance(
                node,
                (
                    ast.Import,
                    ast.ImportFrom,
                    ast.ClassDef,
                    ast.With,
                    ast.AsyncWith,
                    ast.AsyncFunctionDef,
                    ast.Global,
                    ast.Nonlocal,
                    ast.Await,
                    ast.Lambda,
                    ast.While,
                    ast.Yield,
                    ast.YieldFrom,
                    ast.Match,
                    ast.TryStar,
                ),
            ),
            "This Python syntax needs a reviewed project test.",
        )
        if isinstance(node, (ast.FunctionDef, ast.arg)):
            key = node.name if isinstance(node, ast.FunctionDef) else node.arg
            require(not key.startswith("__"), "Private function names are unsupported.")
        if isinstance(node, ast.ExceptHandler):
            require(
                node.type and not (node.name or "").startswith("__"),
                "Unrestricted exception handling needs a project test.",
            )
        if isinstance(node, ast.FormattedValue):
            require(node.format_spec is None, "Custom formatting needs a project test.")
        if isinstance(node, ast.Constant) and type(node.value) in (str, bytes):
            require(len(node.value) <= 8192, "Use shorter literal values.")
        if isinstance(node, ast.Name):
            require(
                not node.id.startswith("__") or node.id == "__name__", "Private runtime names are unsupported."
            )
        if isinstance(node, ast.Attribute):
            require(node.attr in METHODS, "This Python attribute needs a project test.")
        if isinstance(node, ast.Call):
            func = node.func
            require(
                isinstance(func, ast.Name)
                and func.id in names.union(PURE)
                or isinstance(func, ast.Attribute)
                and func.attr in METHODS,
                "Only pure builtins and local functions are supported.",
            )
        if isinstance(node, ast.Constant) and type(node.value) is int:
            require(abs(node.value) <= 10**16, "Very large integers need a project test.")
        if isinstance(node, ast.BinOp):
            require(
                not isinstance(node.op, (ast.Pow, ast.LShift))
                or isinstance(node.right, ast.Constant)
                and type(node.right.value) is int
                and abs(node.right.value) <= 63,
                "The arithmetic operation is outside the bounded adapter.",
            )
    if name not in names:
        return {"defect": "The named function is missing."}
    guard = Guard()
    sys.setrecursionlimit(200)
    tree = ast.fix_missing_locations(Bound().visit(tree))
    safe = {n: getattr(builtins, n) for n in PURE}
    safe.update(pow=guard.power, range=lambda *args: guard.check(range(*args)))
    scope = {
        "__builtins__": safe,
        "__name__": "frostbolt_example",
        "__ice_binary": guard.binary,
        "__ice_call": guard.call,
        "__ice_iter": guard.iterate,
        "__ice_check": guard.check,
    }
    try:
        exec(compile(tree, "<frozen function>", "exec", dont_inherit=True, optimize=0), scope)
        result = scope[name](*args)
    except (RecursionError, MemoryError, OverflowError):
        raise Unavailable("The example exceeded a resource limit.")
    except (NameError, AttributeError):
        raise Unavailable("The selected function needs more of its runtime.")
    except Exception as exc:
        return {"defect": "The function raised " + type(exc).__name__ + "."}
    return {"value": result}


def js_call(ctx, code, name, args, *, exact=False, integer_return=False):
    # QuickJS has no Node, file, DOM or Python bindings. Only basic synchronous
    # scripts and named declarations are supported here.
    if re.search(r"(?m)^\s*(?:import\b|export\s+(?!function\b|const\b|let\b|var\b))", code):
        raise Unavailable("Modules with imports or re-exports need a project test.")
    code = re.sub(r"(?m)^([ \t]*)export[ \t]+(?=function\b|const\b|let\b|var\b)", r"\1", code)
    try:
        ctx.eval("var module = {exports:{}}; var exports=module.exports;")
        ctx.eval(code)
        # name is a validated identifier. The arguments are plain JSON data.
        # Only host-scheduled precision checks can ask for an exact integer.
        # Keep BigInt and the integer actually represented by a large Number
        # out of JSON's potentially lossy numeric formatting.
        exact = exact or integer_return
        exact_result = (
            'if(typeof result==="bigint")return "integer:"+result;'
            + ('if(typeof result!=="number"||!Number.isInteger(result))return "non-integer";'
               if integer_return else '')
            + 'if(typeof result==="number"&&Number.isInteger(result)&&!Number.isSafeInteger(result))'
            'return "integer:"+BigInt(result);'
        ) if exact else ""
        fn = ctx.eval(
            "(function(raw){const f=(typeof "
            + name
            + '==="function"?'
            + name
            + ":module.exports["
            + json.dumps(name)
            + ']);if(typeof f!=="function")return "missing";'
            'let result=f(...JSON.parse(raw));if(result && typeof result.then==="function")return "async";'
            + exact_result
            + 'return JSON.stringify({value:result},(key,v)=>{if(typeof v==="number"&&!Number.isFinite(v))throw Error();return v});})'
        )
        raw = fn(json.dumps(args, allow_nan=False))
        if integer_return and raw=="non-integer":
            return {"defect":"The function did not return a primitive integer."}
        if exact and isinstance(raw,str) and raw.startswith("integer:"):
            value=raw[8:]
            require(re.fullmatch(r"-?(?:0|[1-9][0-9]{0,308})",value), "Use a bounded exact integer.")
            return {"value":int(value)}
        if raw == "missing":
            return {"defect": "The named function is missing."}
        if raw == "async":
            raise Unavailable("Asynchronous functions need a project test.")
        row = json.loads(raw)
        require(isinstance(row, dict) and set(row) == {"value"}, "A synchronous JSON return value is required.")
        return row
    except Unavailable:
        raise
    except Exception as exc:
        if "SyntaxError" in str(exc):
            return {"defect": "The JavaScript source did not parse."}
        raise Unavailable("The standalone JavaScript function could not be evaluated.")


def bounded(value, budget, depth=0):
    require(depth <= 12 and budget[0] > 0, "Return a short JSON value.")
    budget[0] -= 1
    if type(value) is str:
        require(len(value) <= 4000, "String result too large.")
    elif type(value) is int:
        require(value.bit_length() <= 1024, "Integer result too large.")
    elif type(value) is float:
        require(math.isfinite(value), "Number is not finite.")
    elif type(value) in (tuple, list, dict):
        require(len(value) <= 256, "Return a smaller collection.")
        if type(value) is dict:
            require(
                all(type(k) is str and len(k) <= 240 for k in value), "Only short string keys are supported."
            )
        for x in value.values() if type(value) is dict else value:
            bounded(x, budget, depth + 1)
    else:
        require(value is None or type(value) is bool, "Return JSON data.")


def main():
    try:
        row = json.loads(sys.stdin.buffer.read(LIMIT + 32768))
        kind = row["kind"]
        name = row["name"]
        code = row["code"]
        args = row["args"]
        require(
            kind in ("py", "js")
            and len(code.encode()) <= LIMIT
            and isinstance(args, list)
            and re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{0,79}", name),
            "Invalid function request.",
        )
        ctx = prepare(kind)
        if row.get("batch") is True:
            require(0 < len(args) <= 96 and len(code.encode()) <= 65536, "Use a smaller property batch.")
            values = []
            for vector in args:
                require(type(vector) is list and 1 <= len(vector) <= 4, "Invalid argument vector.")
                # A fresh local module or context per input. The inputs never carry the comparison rule.
                if kind == "py":
                    answer = python_call(code, name, vector)
                else:
                    fresh = type(ctx)()
                    fresh.set_memory_limit(48 * 1024 * 1024)
                    fresh.set_max_stack_size(512 * 1024)
                    fresh.set_time_limit(0.25)
                    answer = js_call(fresh, code, name, vector, exact=row.get("exact_integers") is True)
                bounded(answer, [128])
                require(len(json.dumps(answer,allow_nan=False))<=900, "The property produced a large result.")
                values.append(answer)
            result = dict(batch=values)
            bounded(result,[12000])
            return json.dumps(result,allow_nan=False)
        result = python_call(code, name, args) if kind == "py" else js_call(
            ctx, code, name, args, integer_return=row.get("integer_return") is True)
        bounded(result, [512])
        body = json.dumps(result, allow_nan=False)
        require(len(body) <= 12000, "Result too large.")
        return body
    except Unavailable as exc:
        return json.dumps({"gap": str(exc)})
    except Exception:
        return '{"gap":"The isolated function adapter is unavailable."}'


if __name__ == "__main__":
    sys.stdout.write(main())
