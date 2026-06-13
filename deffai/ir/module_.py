"""Module. Port of src/ir/module.ml.

As in the OCaml, the map operations (`empty`/`add`/`fold`/`iter`/`main`/`find`/
`next`/`pp`) operate on the *function map* (`dict[str, Function]`), not on the
`Module` record. Callers pass `module.function_map` to them. The `Module` record
just bundles `function_map` + `globals`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from . import bbpool
from . import cfg as cfg_mod
from .function_ import Function


@dataclass(frozen=True)
class Module:
    function_map: dict
    globals: tuple = ()

    def __hash__(self):
        raise TypeError("Module is not hashable")


def empty() -> dict:
    return {}


def add(name: str, func: Function, m: dict) -> dict:
    m2 = dict(m)
    m2[name] = func
    return m2


def fold(f: Callable, m: dict, acc):
    for k in m:
        acc = f(k, m[k], acc)
    return acc


def iter(f: Callable[[str, Function], None], m: dict) -> None:
    for k in m:
        f(k, m[k])


def main(m: dict) -> Function:
    # OCaml fold keeps the LAST (highest-key) function whose name starts with "main".
    result = None
    for k in sorted(m):
        if m[k].function_name.startswith("main"):
            result = m[k]
    if result is None:
        raise ValueError("No main function exists")
    return result


def find(s: str, m: dict) -> Function:
    result = None
    for k in sorted(m):
        if m[k].function_name.startswith(s):
            result = m[k]
    if result is None:
        raise ValueError("No target function exists")
    return result


def next(bb_name: str, m: dict) -> list:
    bb = bbpool.find_bb(bb_name)
    func = bb.func_name
    cfg = find(func, m).cfg
    return cfg_mod.next(bb, cfg)


def pp(m: dict) -> str:
    out = ""
    for k in sorted(m):
        out += f"{k} -> {m[k].function_name}\n"
    return out
