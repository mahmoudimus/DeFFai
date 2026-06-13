"""Instruction + basic-block context. Port of src/ir/stmt.ml."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from . import inst as inst_mod
from .inst import Inst


@dataclass(frozen=True)
class Loc:
    line: int
    col: int

    def pp(self) -> str:
        return f"loc:(line:{self.line}; col:{self.col})\n"


@dataclass(frozen=True)
class Stmt:
    bb_name: str
    index: int
    inst: Inst
    loc: Optional[Loc] = None


def pp(s: Stmt) -> str:
    if s.loc is None:
        return f"{inst_mod.pp(s.inst)}\n"
    return f"{inst_mod.pp(s.inst)}; {s.loc.pp()}\n"
