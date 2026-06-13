"""Standalone abstract address domain. Port of transformer/absAddr.ml.

(absValue.ml carries its own near-identical copy of this domain; the only
difference is the `pp` spacing — see abs_value.Addr. This standalone module is
ported for completeness.)
"""
from __future__ import annotations

from dataclasses import dataclass


class AddrVal:
    __slots__ = ()


@dataclass(frozen=True)
class AddrSet(AddrVal):
    s: frozenset

    def __post_init__(self):
        object.__setattr__(self, "s", frozenset(self.s))


@dataclass(frozen=True)
class _AddrTop(AddrVal):
    pass


@dataclass(frozen=True)
class _AddrBot(AddrVal):
    pass


AddrTop = _AddrTop()
AddrBot = _AddrBot()

bot = AddrBot
top = AddrTop


def le(v1: AddrVal, v2: AddrVal) -> bool:
    match (v1, v2):
        case (_, _AddrTop()) | (_AddrBot(), _):
            return True
        case (_AddrTop(), _) | (_, _AddrBot()):
            return False
        case (AddrSet(s=s1), AddrSet(s=s2)):
            return s1 <= s2
    raise ValueError("AddrVal.le")


def join(v1: AddrVal, v2: AddrVal) -> AddrVal:
    match (v1, v2):
        case (_AddrTop(), _) | (_, _AddrTop()):
            return AddrTop
        case (_AddrBot(), _):
            return v2
        case (_, _AddrBot()):
            return v1
        case (AddrSet(s=s1), AddrSet(s=s2)):
            return AddrSet(s1 | s2)
    raise ValueError("AddrVal.join")


def meet(v1: AddrVal, v2: AddrVal) -> AddrVal:
    match (v1, v2):
        case (_AddrBot(), _) | (_, _AddrBot()):
            return AddrBot
        case (_AddrTop(), _):
            return v2
        case (_, _AddrTop()):
            return v1
        case (AddrSet(s=s1), AddrSet(s=s2)):
            return AddrSet(s1 & s2)
    raise ValueError("AddrVal.meet")


def alpha(n: str) -> AddrVal:
    return AddrSet(frozenset({n}))


def fold(f, s: AddrVal, init):
    match s:
        case AddrSet(s=inner):
            acc = init
            for v in sorted(inner):
                acc = f(v, acc)
            return acc
        case _:
            raise ValueError("fold Error")


def min_elt(s: AddrVal):
    match s:
        case AddrSet(s=inner):
            return min(inner)
        case _:
            raise ValueError("fold Error")


def pp(v: AddrVal) -> str:
    match v:
        case _AddrTop():
            return "AddrTop"
        case _AddrBot():
            return "AddrBot"
        case AddrSet(s=inner):
            return "".join("{%s}" % x for x in sorted(inner))
    raise ValueError("AddrVal.pp")
