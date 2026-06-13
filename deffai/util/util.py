"""Text parsers over the LLVM textual form. Port of src/util/util.ml.

Operate on `value_text(v)` (= `str(llvmlite.ValueRef)`), which matches OCaml's
`Llvm.string_of_llvalue`. `Z.t` -> Python `int`.
"""
from __future__ import annotations

import re

from deffai.ir import type_ as T

_WS = re.compile(r"[\r\n\t ]")
_WS_LT_GT = re.compile(r"[\r\n\t <>]")


def get_name(text: str) -> str:
    return _WS.sub("", text.split("=")[0])


def get_bbname(text: str, default: str = "entry") -> str:
    parts = text.split(":")
    if len(parts) == 1:
        return default
    return _WS.sub("", parts[0])


def get_type(s: str) -> T.Type:
    n = _WS.sub("", s.split(" ")[0])
    if n == "i32":
        return T.Integer(32)
    if n == "i1":
        return T.Integer(1)
    if n == "float":
        return T.Float
    if n == "double":
        return T.Double
    raise ValueError("type error")


def get_int(s: str) -> int:
    n = _WS.sub("", s.split(" ")[1])
    if n == "true":
        return 1
    if n == "false":
        return 0
    return int(n)


def get_float(s: str) -> float:
    f = _WS.sub("", s.split(" ")[1])
    return float(f)


def get_fname(text: str) -> str:
    after_at = text.split("@")[1]
    before_paren = after_at.split(")")[0]
    return _WS.sub("", before_paren) + ")"


def get_fname_from_bb(s: str) -> str:
    return _WS.sub("", s.split("#")[0])


def is_global(s: str) -> bool:
    return s.startswith("@")
