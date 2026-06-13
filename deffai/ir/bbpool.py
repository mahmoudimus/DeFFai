"""Global pool of basic blocks. Port of src/ir/bbpool.ml.

`pool` is a module-level mutable global (the OCaml `ref`). Map operations are
persistent: `add` returns a NEW dict and callers reassign `bbpool.pool`, so a
snapshot (`old = bbpool.pool`) stays valid after later adds — this is relied on
by fla_analyzer's `bbpool_no_prune` snapshot. (Per-add O(n) copy; can be swapped
for a persistent map later if it matters.)
"""
from __future__ import annotations

from typing import Callable, Optional

from .basicblock import Basicblock

PoolMap = dict


def empty() -> dict:
    return {}


def find(bb_name: str, m: dict) -> Basicblock:
    return m[bb_name]


def add(bb_name: str, bb: Basicblock, m: dict) -> dict:
    m2 = dict(m)
    m2[bb_name] = bb
    return m2


def iter(f: Callable[[str, Basicblock], None], m: dict) -> None:
    for k in m:
        f(k, m[k])


def fold(f: Callable, m: dict, acc):
    for k in m:
        acc = f(k, m[k], acc)
    return acc


def mem(bb_name: str, m: dict) -> bool:
    return bb_name in m


# The central mutable global.
pool: dict = empty()


def reset() -> None:
    global pool
    pool = empty()


def find_bb(bb_name: str) -> Basicblock:
    if mem(bb_name, pool):
        return find(bb_name, pool)
    raise KeyError("bbpool not found")


def find_bb_from_pool(bb_name: str, bbpool: dict) -> Basicblock:
    if mem(bb_name, bbpool):
        return find(bb_name, bbpool)
    raise KeyError("bbpool not found")


def pp(m: dict) -> str:
    out = ""
    for k in m:
        out += f"{k} -> {m[k].bb_name}\n"
    return out
