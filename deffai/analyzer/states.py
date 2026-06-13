"""Analysis state: Basicblock -> (context -> abstract memory).
Port of src/analyzer/states.ml (`Make(Ctxt)(AbsMem)`, collapsed to the FLA
binding).

Represented as `dict[Basicblock, dict[FlaCtxt, memory]]`. Keys are the frozen,
hashable IR/context value types (OCaml keys these maps by structural compare).
`update` *joins* a new memory into any existing (bb, ctxt) entry. `mem_` is the
OCaml `mem'` (bb membership); `mem` is the (bb, ctxt) membership.
"""
from __future__ import annotations

from typing import Callable

from deffai.fla import flactxt as Ctxt
from deffai.fla.abs_memory import AbstractMemory as AbsMem


class No_state(Exception):
    pass


def empty() -> dict:
    return {}


def find(bb, s: dict) -> dict:
    return s[bb]                       # raises KeyError (OCaml Not_found)


def mem_(bb, s: dict) -> bool:         # OCaml mem'
    return bb in s


def mem(bb_ctxt, s: dict) -> bool:
    bb, ctxt = bb_ctxt
    return bb in s and ctxt in s[bb]


def find_mem(bb_ctxt, s: dict):
    bb, ctxt = bb_ctxt
    try:
        return s[bb][ctxt]
    except KeyError:
        raise No_state


def find_mem_option(bb_ctxt, s: dict):
    bb, ctxt = bb_ctxt
    inner = s.get(bb)
    if inner is None:
        return None
    return inner.get(ctxt)


def update(bb_ctxt, m, s: dict) -> dict:
    bb, ctxt = bb_ctxt
    s2 = dict(s)
    if bb in s2:
        inner = dict(s2[bb])
        if ctxt in inner:
            inner[ctxt] = AbsMem.join(inner[ctxt], m)   # join existing with new
        else:
            inner[ctxt] = m
        s2[bb] = inner
    else:
        s2[bb] = {ctxt: m}
    return s2


def iter(f: Callable, s: dict) -> None:
    for bb in s:
        f(bb, s[bb])


def fold_(f: Callable, ctxt_mem: dict, acc):    # OCaml fold'
    for ctxt in ctxt_mem:
        acc = f(ctxt, ctxt_mem[ctxt], acc)
    return acc


def pp_ctxt_mem(m: dict) -> str:
    body = "".join(f"{Ctxt.pp(ctxt)} ↦\n{AbsMem.pp(mem)}\n" for ctxt, mem in m.items())
    return f"[{body}]"


def pp(s: dict) -> str:
    # OCaml prints the bb header to stdout (colored); here it's folded into the string.
    parts = []
    for bb, m in s.items():
        parts.append(f"<{bb.bb_name}> ↦\n{pp_ctxt_mem(m)}\n")
    return "\n\n".join(parts)
