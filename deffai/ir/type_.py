"""CaLLi type system. Port of src/ir/type.ml.

OCaml variant `t` becomes a `Type` base with frozen-dataclass cases. Nullary
cases (Float, Double, Label, Void, Undef) are exposed as module-level singletons
so equality works structurally (frozen dataclasses with no fields compare equal).
"""
from __future__ import annotations

from dataclasses import dataclass


class Type:
    """Base for all CaLLi types. Cases are the frozen dataclasses below."""

    __slots__ = ()


@dataclass(frozen=True)
class Integer(Type):
    bitwidth: int


@dataclass(frozen=True)
class Pointer(Type):
    ty: Type


@dataclass(frozen=True)
class Vector(Type):
    size: int
    ty: Type


@dataclass(frozen=True)
class Array(Type):
    size: int
    ty: Type


@dataclass(frozen=True)
class _Float(Type):
    pass


@dataclass(frozen=True)
class _Double(Type):
    pass


@dataclass(frozen=True)
class _Label(Type):
    pass


@dataclass(frozen=True)
class _Void(Type):
    pass


@dataclass(frozen=True)
class _Undef(Type):
    pass


Float = _Float()
Double = _Double()
Label = _Label()
Void = _Void()
Undef = _Undef()


def get_bitwidth(ty: Type) -> int:
    match ty:
        case Integer(bitwidth=bw):
            return 8 if bw < 8 else bw
        case Pointer():
            return 8
        case Vector(ty=elem):
            return get_bitwidth(elem)
        case Array(ty=elem, size=size):
            return get_bitwidth(elem) * size
        case _:
            raise ValueError("Type.get_bitwidth : Not implemented yet")


def get_size(ty: Type) -> int:
    match ty:
        case Vector(size=size):
            return size
        case Array(size=size):
            return size
        case _:
            raise ValueError("Type.get_size : Theres no size for ty")


def pp(ty: Type) -> str:
    match ty:
        case Integer(bitwidth=bw):
            return f"i{bw}"
        case _Float():
            return "float"
        case Pointer(ty=elem):
            return f"{pp(elem)}*"
        case Vector(size=size, ty=elem):
            return f"<{size} x {pp(elem)}>"
        case Array(size=size, ty=elem):
            return f"[{size} x {pp(elem)}]"
        case _Label():
            return "label"
        case _Void():
            return "void"
        case _Double():
            return "double"
        case _Undef():
            return "undef"
        case _:
            raise ValueError(f"Type.pp : unknown type {ty!r}")
