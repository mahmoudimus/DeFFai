"""Control flow graph (adjacency list). Port of src/ir/cfg.ml.

A CFG is a dict `{bb_name: [succ_names]}`. `add`/`map` are persistent (return new
dicts). `visit`/`visit_` are module-level globals matching the OCaml refs.
"""
from __future__ import annotations

from typing import Callable

from . import bbpool
from .basicblock import Basicblock


def empty() -> dict:
    return {}


def find(bb_name: str, cfg: dict) -> list:
    return cfg[bb_name]


def add(bb_name: str, succs: list, cfg: dict) -> dict:
    c2 = dict(cfg)
    c2[bb_name] = succs
    return c2


def fold(f: Callable, cfg: dict, acc):
    for k in cfg:
        acc = f(k, cfg[k], acc)
    return acc


def iter(f: Callable[[str, list], None], cfg: dict) -> None:
    for k in cfg:
        f(k, cfg[k])


def map(f: Callable[[list], list], cfg: dict) -> dict:
    return {k: f(v) for k, v in cfg.items()}


def mem(bb_name: str, cfg: dict) -> bool:
    return bb_name in cfg


def next(bb: Basicblock, cfg: dict) -> list:
    """Successor basic blocks (looked up in the global bbpool)."""
    return [bbpool.find(b, bbpool.pool) for b in cfg[bb.bb_name]]


def pp(cfg: dict) -> str:
    out = ""
    for k in cfg:
        out += f"{k} -> "
        for b in cfg[k]:
            out += f"{b} "
        out += "\n"
    return out


def entry(cfg: dict) -> str:
    # OCaml builds all keys in descending order, then keeps those that are not a
    # successor of any node, and returns the head (largest key among entries).
    keys_desc = sorted(cfg.keys(), reverse=True)
    succ_nodes = set()
    for succs in cfg.values():
        succ_nodes.update(succs)
    entrys = [k for k in keys_desc if k not in succ_nodes]
    return entrys[0]


# --- traversals with module-level visit sets (faithful to the OCaml refs) ---

visit: set = set()
visit_: set = set()


def reset() -> None:
    global visit, visit_
    visit = set()
    visit_ = set()


def iter_from_entry(f: Callable[[str], None], entry_name: str, cfg: dict) -> None:
    global visit

    def go(bb: Basicblock) -> None:
        if bb.bb_name in visit:
            return
        f(bb.bb_name)
        succs = next(bb, cfg)
        visit.add(bb.bb_name)
        for succ in succs:
            go(succ)

    go(bbpool.find(entry_name, bbpool.pool))
    visit = set()


def iter_cfg(f: Callable[[str], None], entry_name: str, cfg: dict) -> None:
    global visit_

    def go(bb: str) -> None:
        if bb in visit_:
            return
        visit_.add(bb)
        f(bb)
        for succ in find(bb, cfg):
            go(succ)

    go(entry_name)
    visit_ = set()
