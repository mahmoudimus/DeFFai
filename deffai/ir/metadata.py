"""Instruction metadata / aliases. Port of src/ir/metadata.ml.

`Alias.t` is an OCaml `String` map; here a `dict[str, AliasTy]`. The OCaml map is
persistent (immutable) so `add` returns a new dict. Iteration is in sorted key
order to match OCaml `Map` ordering. The stray `Format.printf "alias : "` in the
OCaml `pp` is folded into the returned string here.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import expr as expr_mod
from .cond import Cond
from .expr import Expr


class AliasTy:
    __slots__ = ()


@dataclass(frozen=True)
class Pointer(AliasTy):
    expr: Expr


@dataclass(frozen=True)
class Predicate(AliasTy):
    cond: Cond
    operand0: Expr
    operand1: Expr


class Alias:
    """String -> AliasTy persistent map, modelled as an immutable dict."""

    @staticmethod
    def empty() -> dict[str, AliasTy]:
        return {}

    @staticmethod
    def add(k: str, v: AliasTy, m: dict[str, AliasTy]) -> dict[str, AliasTy]:
        m2 = dict(m)
        m2[k] = v
        return m2

    @staticmethod
    def find(k: str, m: dict[str, AliasTy]) -> AliasTy:
        return m[k]

    @staticmethod
    def find_opt(k: str, m: dict[str, AliasTy]):
        return m.get(k)

    @staticmethod
    def pp(a: dict[str, AliasTy]) -> str:
        ppe = expr_mod.pp
        out = "alias : "
        for k in sorted(a):
            v = a[k]
            match v:
                case Pointer(expr=e):
                    out += f"{k}<->*({ppe(e)}) "
                case Predicate(cond=cond, operand0=o0, operand1=o1):
                    out += f"{k}<->({cond.pp()} {ppe(o0)} {ppe(o1)}) "
        return out


class Metadata:
    __slots__ = ()


@dataclass(frozen=True)
class _Empty(Metadata):
    pass


@dataclass(frozen=True)
class Meta(Metadata):
    alias: dict[str, AliasTy]

    def __hash__(self):  # alias dict is unhashable; Meta is not used as a key
        raise TypeError("Meta is not hashable")


Empty = _Empty()


def pp(meta: Metadata) -> str:
    match meta:
        case _Empty():
            return "empty metadata"
        case Meta(alias=alias):
            return Alias.pp(alias)
        case _:
            raise ValueError(f"Metadata.pp : unknown {meta!r}")
