"""Private Python bridge to the checked, system-installed Z3 library.

This file is also the entire optional z3/__init__.py in the plugin's own
virtual environment. No foreign interpreter, .pth file, PYTHONPATH, system
site-packages or project search path is added. Load only reviewed source.
"""
import builtins as _b
import hashlib as _h
import importlib.abc as _abc
import importlib.util as _u
from pathlib import Path as _Path
import sys as _sys

ROOT = _Path("/opt/homebrew/Cellar/z3/5.4.1")
LIB = ROOT / "lib/libz3.5.4.1.0.dylib"
SOURCES = ROOT / "lib/python3.15/site-packages/z3"
NATIVE = "d6933705e7b838bcc411fac9afb3ae69f0d4080c4f34aee28d1e848fd53bca56"
WRAPPER = "ca0830517edaa22cb285046753a3627c50104865594c3956e1ff31319ae96ccb"


def checked():
    if (SOURCES.resolve(strict=True) != SOURCES or LIB.resolve(strict=True) != LIB
            or (LIB.parent / "libz3.dylib").resolve(strict=True) != LIB):
        raise ImportError("Z3 paths changed.")
    with LIB.open("rb") as file:
        if _h.file_digest(file, "sha256").hexdigest() != NATIVE:
            raise ImportError("Z3 library changed.")
    code = {}
    digest = _h.sha256()
    for path in sorted(SOURCES.glob("*.py")):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_000_000:
            raise ImportError("Z3 source changed.")
        blob = path.read_bytes()
        code[path.stem] = blob
        digest.update(path.name.encode() + b"\0" + _h.sha256(blob).digest())
    if digest.hexdigest() != WRAPPER:
        raise ImportError("Z3 Python binding changed.")
    return code


def _load():
    class Sources(_abc.MetaPathFinder, _abc.Loader):
        def find_spec(self, fullname, path, target=None):
            if fullname.startswith("z3.") and fullname[3:] in sources:
                return _u.spec_from_loader(fullname, self)

        def create_module(self, spec):
            return None

        def exec_module(self, mod):
            name = mod.__name__[3:]
            mod.__file__ = str(SOURCES / (name + ".py"))
            exec(compile(sources[name], mod.__file__, "exec"), mod.__dict__)

    sources = checked()
    # z3core normally tries the current directory first. Override the loader
    # search list before importing so project libraries cannot take precedence.
    missing = object()
    old = getattr(_b, "Z3_LIB_DIRS", missing)
    loader = Sources()
    try:
        _sys.meta_path.insert(0, loader)
        _b.Z3_LIB_DIRS = [str(LIB.parent)]
        exec(compile(sources["__init__"], str(SOURCES / "__init__.py"), "exec"), globals())
        from ctypes.util import dllist
        if get_version_string() != "5.4.1" or not any(
            name and "libz3" in name and _Path(name).resolve() == LIB for name in dllist()
        ):
            raise ImportError("Unexpected solver version.")
    finally:
        _sys.meta_path.remove(loader)
        if old is missing:
            del _b.Z3_LIB_DIRS
        else:
            _b.Z3_LIB_DIRS = old


if __name__ == "z3":
    _load()
