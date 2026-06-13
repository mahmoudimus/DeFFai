"""Abstract memory (variable -> abstract value). Port of
src/analyzer/abstractMemory.ml.

The OCaml `Make(AbsVal)` functor collapses to a concrete binding: subclass
`AbstractMemory` and set `_dom` to the value domain module (see
`deffai.fla.abs_memory`). Module-style API (all ops take memory values), matching
the OCaml.

Memory values: `Mem(dict[str, val])` | `MemBot`. `update`/`join`/`widen` copy the
dict so stored states never alias (immutable semantics, important for the
fixpoint). Note the OCaml quirk: an *empty* `Mem` compares equal to `empty` and
is therefore treated as bot by `is_bot`, and `join` collapses an empty result to
`MemBot`.
"""
from __future__ import annotations

from dataclasses import dataclass, field


class MemState:
    pass


@dataclass
class Mem(MemState):
    m: dict = field(default_factory=dict)


@dataclass
class _MemBot(MemState):
    pass


MemBot = _MemBot()


class AbstractMemory:
    _dom = None  # set by concrete subclass

    bot = MemBot

    @classmethod
    def empty(cls) -> MemState:
        return Mem({})

    @classmethod
    def is_bot(cls, m: MemState) -> bool:
        if isinstance(m, Mem) and m.m == {}:
            return True
        if m is MemBot:
            return True
        return False

    @classmethod
    def find_opt(cls, x: str, mem: MemState):
        match mem:
            case Mem(m=m):
                return m.get(x)
            case _MemBot():
                return None

    @classmethod
    def find(cls, x: str, mem: MemState):
        dom = cls._dom
        match mem:
            case Mem(m=m):
                if x == "":
                    return dom.top
                return m.get(x, dom.top)
            case _MemBot():
                return dom.bot

    @classmethod
    def update(cls, x: str, v, mem: MemState) -> MemState:
        match mem:
            case Mem(m=m):
                m2 = dict(m)
                m2[x] = v
                return Mem(m2)
            case _MemBot():
                return cls.update(x, v, cls.empty())

    @classmethod
    def le(cls, mem1: MemState, mem2: MemState) -> bool:
        dom = cls._dom
        match (mem1, mem2):
            case (_MemBot(), _):
                return True
            case (Mem(m=m1), Mem(m=m2)):
                return all(x in m2 and dom.le(v, m2[x]) for x, v in m1.items())
            case (_, _MemBot()):
                return False

    @classmethod
    def join(cls, mem1: MemState, mem2: MemState) -> MemState:
        dom = cls._dom
        match (mem1, mem2):
            case (_MemBot(), _):
                return mem2
            case (_, _MemBot()):
                return mem1
            case (Mem(m=m1), Mem(m=m2)):
                out = dict(m1)
                for x, v2 in m2.items():
                    out[x] = dom.join(out[x], v2) if x in out else v2
                mem = Mem(out)
                return MemBot if mem == cls.empty() else mem

    @classmethod
    def widen(cls, mem1: MemState, mem2: MemState) -> MemState:
        dom = cls._dom
        match (mem1, mem2):
            case (Mem(m=m1), Mem(m=m2)):
                out = dict(m1)
                for x, v2 in m2.items():
                    out[x] = dom.widen(out[x], v2) if x in out else v2
                return Mem(out)
            case (_MemBot(), _MemBot()):
                return MemBot
            case (_MemBot(), Mem()):
                return mem2
            case _:
                raise ValueError("mem widen...")

    @classmethod
    def meet(cls, mem1: MemState, mem2: MemState) -> MemState:
        raise ValueError("not implemented")

    @classmethod
    def pp(cls, mem: MemState) -> str:
        dom = cls._dom
        match mem:
            case _MemBot():
                return "bot\n"
            case Mem(m=m):
                body = "\n".join(f" {s} ↦ {dom.pp(v)}" for s, v in sorted(m.items()))
                return f"[{body}]\n"
