"""Compatibility import for checks written before Iceblock."""

import sys as _sys
from iceblock_bounded import integer_program

_sys.modules[__name__ + ".integer_program"] = integer_program
