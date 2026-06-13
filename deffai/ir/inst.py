"""Non-terminating instructions. Port of src/ir/inst.ml.

List-bearing cases (Call.args, GetElementPtr.index, NPrune.value) store tuples.

Note: the OCaml `Inst.pp` for `Call` and `Metadata.pp` use `Format.printf`
(stdout) rather than the passed formatter, which is almost certainly an
oversight. Here `pp(Call ...)` returns the intended `"call <name>"` text so dot
output and dumps are complete; the stray stdout side effect is not reproduced.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import expr as expr_mod
from . import type_
from .cond import Cond
from .expr import Expr
from .op import Op
from .type_ import Type


class Inst:
    __slots__ = ()


@dataclass(frozen=True)
class BinaryOp(Inst):
    name: str
    op: Op
    operand0: Expr
    operand1: Expr
    ty: Type


@dataclass(frozen=True)
class Alloc(Inst):
    name: str
    ty: Type


@dataclass(frozen=True)
class Store(Inst):
    operand: Expr
    name: str
    ty: Type


@dataclass(frozen=True)
class Load(Inst):
    name: str
    operand: Expr
    ty: Type


@dataclass(frozen=True)
class ICmp(Inst):
    name: str
    cond: Cond
    operand0: Expr
    operand1: Expr
    ty: Type


@dataclass(frozen=True)
class Select(Inst):
    name: str
    cond: Expr
    operand0: Expr
    operand1: Expr
    ty: Type


@dataclass(frozen=True)
class ReturnSite(Inst):
    name: str
    ty: Type


@dataclass(frozen=True)
class Call(Inst):
    name: str
    callee: str
    args: tuple[Expr, ...]
    ty: Type


@dataclass(frozen=True)
class GetElementPtr(Inst):
    name: str
    ty: Type
    operand: Expr
    index: tuple[Expr, ...]


@dataclass(frozen=True)
class BitCast(Inst):
    name: str
    operand: Expr
    ty: Type


@dataclass(frozen=True)
class Sext(Inst):
    name: str
    operand: Expr
    ty: Type


@dataclass(frozen=True)
class Zext(Inst):
    name: str
    operand: Expr
    ty: Type


@dataclass(frozen=True)
class Prune(Inst):
    cond: str
    value: Expr


@dataclass(frozen=True)
class NPrune(Inst):
    cond: str
    value: tuple[Expr, ...]


@dataclass(frozen=True)
class Trunc(Inst):
    name: str
    operand: Expr
    ty: Type


@dataclass(frozen=True)
class _Other(Inst):
    pass


Other = _Other()


def pp(inst: Inst) -> str:
    ppe = expr_mod.pp
    ppt = type_.pp
    match inst:
        case BinaryOp(name=name, op=op, operand0=o0, operand1=o1):
            return f"{name} = {op.pp()} {ppe(o0)} {ppe(o1)}"
        case Alloc(name=name, ty=ty):
            return f"{name} = alloc {ppt(ty)}"
        case Store(operand=operand, name=name, ty=ty):
            return f"store {ppe(operand)} {ppt(ty)} {name}"
        case Load(name=name, operand=operand):
            return f"{name} = load {ppe(operand)}"
        case ICmp(name=name, cond=cond, operand0=o0, operand1=o1):
            return f"{name} = icmp {cond.pp()} {ppe(o0)} {ppe(o1)}"
        case Select(name=name, cond=cond, operand0=o0, operand1=o1):
            return f"{name} = select {ppe(cond)} {ppe(o0)} {ppe(o1)}"
        case ReturnSite(name=name, ty=ty):
            return f"{name} = {ppt(ty)}(call return)"
        case GetElementPtr(name=name, ty=ty, operand=operand, index=index):
            return f"{name} = getelementptr {ppt(ty)} {ppe(operand)}" + "".join(
                f", {ppe(idx)}" for idx in index
            )
        case BitCast(name=name, operand=operand, ty=ty):
            return f"{name} = bitcast {ppe(operand)} to {ppt(ty)}"
        case Zext(name=name, operand=operand, ty=ty):
            return f"{name} = zext {ppe(operand)} to {ppt(ty)}"
        case Sext(name=name, operand=operand, ty=ty):
            return f"{name} = sext {ppe(operand)} to {ppt(ty)}"
        case Call(name=name):
            return f"call {name}"
        case Prune(cond=cond, value=value):
            return f"prune {cond} {ppe(value)}"
        case NPrune(cond=cond, value=value):
            return f"!prune {cond} " + ", ".join(ppe(a) for a in value)
        case Trunc(name=name, operand=operand, ty=ty):
            return f"{name} = trunc {ppe(operand)} to {ppt(ty)}"
        case _Other():
            return "Other"
        case _:
            raise ValueError(f"Inst.pp : unknown inst {inst!r}")
