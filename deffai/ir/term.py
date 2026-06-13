"""Terminator instructions. Port of src/ir/term.ml.

`Switch.succ` is a tuple of (case, succ) Expr pairs; `CallSite.args` a tuple.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import expr as expr_mod
from .expr import Expr


class Term:
    __slots__ = ()


@dataclass(frozen=True)
class Br(Term):
    bb_name: str
    succ: Expr


@dataclass(frozen=True)
class CondBr(Term):
    bb_name: str
    cond: Expr
    succ0: Expr
    succ1: Expr


@dataclass(frozen=True)
class Switch(Term):
    bb_name: str
    cond: Expr
    default_succ: Expr
    succ: tuple[tuple[Expr, Expr], ...]


@dataclass(frozen=True)
class Ret(Term):
    bb_name: str
    ret: Expr


@dataclass(frozen=True)
class Exit(Term):
    bb_name: str


@dataclass(frozen=True)
class CallSite(Term):
    bb_name: str
    callee: str
    args: tuple[Expr, ...]


@dataclass(frozen=True)
class _Other(Term):
    pass


Other = _Other()


def pp_switch_succ(succ: tuple[tuple[Expr, Expr], ...]) -> str:
    ppe = expr_mod.pp
    body = ",\\l ".join(f"{ppe(e1)} {ppe(e2)}" for (e1, e2) in succ)
    return "\\l" + body


def pp(term: Term) -> str:
    ppe = expr_mod.pp
    match term:
        case CallSite(callee=callee, args=args):
            return f"call {callee}(" + "".join(ppe(arg) for arg in args) + ")"
        case Br(succ=succ):
            return f"br {ppe(succ)}"
        case CondBr(cond=cond, succ0=s0, succ1=s1):
            return f"condbr {ppe(cond)} {ppe(s0)} {ppe(s1)}"
        case Ret(ret=ret):
            return f"ret {ppe(ret)}"
        case Exit():
            return "exit"
        case Switch(cond=cond, default_succ=default_succ, succ=succ):
            return f"switch {ppe(cond)} {ppe(default_succ)} [{pp_switch_succ(succ)}]"
        case _Other():
            return "other"
        case _:
            raise ValueError(f"Term.pp : unknown term {term!r}")
