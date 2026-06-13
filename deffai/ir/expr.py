"""Expressions / values. Port of src/ir/expr.ml.

OCaml `Z.t` constants become Python `int` (arbitrary precision natively).
List-bearing cases (Vector/Array) store tuples so the frozen dataclasses are
hashable.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import type_
from .type_ import Type


@dataclass(frozen=True)
class TypedVar:
    ty: Type
    name: str


class Expr:
    __slots__ = ()


@dataclass(frozen=True)
class ConstInt(Expr):
    ty: Type
    value: int


@dataclass(frozen=True)
class ConstFP(Expr):
    ty: Type
    value: float


@dataclass(frozen=True)
class Name(Expr):
    var: TypedVar


@dataclass(frozen=True)
class Vector(Expr):
    ty: Type
    value: tuple[Expr, ...]


@dataclass(frozen=True)
class Array(Expr):
    ty: Type
    value: tuple[Expr, ...]


@dataclass(frozen=True)
class Void(Expr):
    ty: Type


@dataclass(frozen=True)
class _Undef(Expr):
    pass


Undef = _Undef()


def typed_var_of_expr(expr: Expr) -> TypedVar:
    match expr:
        case Name(var=v):
            return v
        case _:
            raise ValueError("typed_var_of_expr : Not a Name")


def get_type(expr: Expr) -> Type:
    match expr:
        case ConstInt(ty=ty):
            return ty
        case ConstFP(ty=ty):
            return ty
        case Vector(ty=ty):
            return ty
        case Name(var=v):
            return v.ty
        case Array(ty=ty):
            return ty
        case Void(ty=ty):
            return ty
        case _Undef():
            raise ValueError("get_type undef")
        case _:
            raise ValueError(f"get_type : unknown expr {expr!r}")


def pp(expr: Expr) -> str:
    match expr:
        case ConstInt(ty=ty, value=value):
            return f"{type_.pp(ty)} {value}"
        case ConstFP(ty=ty, value=value):
            return f"{type_.pp(ty)} {value:f}"
        case Name(var=v):
            return f"{type_.pp(v.ty)} {v.name}"
        case Vector(ty=ty, value=value):
            return f"{type_.pp(ty)} <" + "".join(f"{pp(v)}," for v in value) + ">"
        case Array(ty=ty, value=value):
            return f"{type_.pp(ty)} [" + "".join(f"{pp(v)}," for v in value) + "]"
        case Void():
            return "void"
        case _Undef():
            return "undef"
        case _:
            raise ValueError(f"Expr.pp : unknown expr {expr!r}")
