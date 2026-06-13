"""Basic block. Port of src/ir/basicblock.ml.

`loc` is the LLVM-IR block name (per the OCaml comment). `stmts` is a tuple so
the dataclass stays immutable/hashable, matching OCaml's immutable records.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import inst as inst_mod
from . import term as term_mod
from .stmt import Stmt
from .term import Term


@dataclass(frozen=True)
class Basicblock:
    func_name: str
    bb_name: str
    stmts: tuple[Stmt, ...]
    term: Term
    loc: str


def pp(bb: Basicblock) -> str:
    out = f"<{bb.bb_name}> (loc:{bb.loc})\n"
    for stmt in bb.stmts:
        out += f"{inst_mod.pp(stmt.inst)}\n"
    out += term_mod.pp(bb.term)
    return out
