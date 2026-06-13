"""Interprocedural CFG. Port of src/analyzer/icfg.ml (`Make(AbsMem)(Ctxt)`,
collapsed to the FLA binding).

The FLA analyzer only uses `preds_intra` and `next_intra` (intraprocedural; they
read the function's own cfg and apply the context). `make`/`next`/`succ` are
ported faithfully for completeness; for FLA there are no `CallSite` terminators,
so `make` is just the union of function cfgs.
"""
from __future__ import annotations

from typing import Callable

from deffai.fla import flactxt as Ctxt
from deffai.ir import bbpool
from deffai.ir import cfg as cfg_mod
from deffai.ir import module_ as Module
from deffai.ir import term as term_mod


def empty() -> dict:
    return {}


def find(k: str, g: dict) -> list:
    return g[k]


def add(k: str, v: list, g: dict) -> dict:
    g2 = dict(g)
    g2[k] = v
    return g2


def iter(f: Callable, g: dict) -> None:
    for k in g:
        f(k, g[k])


def fold(f: Callable, g: dict, acc):
    for k in g:
        acc = f(k, g[k], acc)
    return acc


def make(function_map: dict) -> dict:
    # union of all function cfgs; on key conflict keep the existing (accumulator)
    icfg: dict = {}
    for fname in sorted(function_map):
        func = function_map[fname]
        for k, v in func.cfg.items():
            if k not in icfg:
                icfg[k] = v
    # add call/return edges for CallSite terminators (none under FLA)
    for bb_name in list(icfg.keys()):
        bb = bbpool.find_bb(bb_name)
        match bb.term:
            case term_mod.CallSite(callee=callee):
                f = Module.find(bb.func_name, function_map)
                if bbpool.mem(callee + "#entry", bbpool.pool):
                    icfg = add(bb_name, [callee + "#entry"] + cfg_mod.find(bb_name, f.cfg), icfg)
                nxt = cfg_mod.next(bb, f.cfg)[0]
                if bbpool.mem(callee + "#exit", bbpool.pool):
                    icfg = add(callee + "#exit", [nxt.bb_name] + find(callee + "#exit", icfg), icfg)
            case _:
                pass
    return icfg


def preds_intra(bb, _icfg, m: dict) -> list:
    f = Module.find(bb.func_name, m)
    out = []
    for bb_name, nexts in f.cfg.items():
        if bb.bb_name in nexts:
            out.insert(0, bbpool.find_bb(bb_name))   # OCaml prepends
    return out


def next_fallback(bb, m: dict) -> list:
    f = Module.find(bb.func_name, m)
    return cfg_mod.next(bb, f.cfg)


def next_intra(bb, ctxt, mem, _icfg, m: dict) -> list:
    f = Module.find(bb.func_name, m)
    next_bb_list = cfg_mod.next(bb, f.cfg)
    return Ctxt.apply(bb, next_bb_list, ctxt, mem)


def succ(bb, icfg: dict) -> list:
    return [bbpool.find(b, bbpool.pool) for b in icfg[bb.bb_name]]


def next(bb, ctxt, mem, icfg: dict, m: dict) -> list:
    bb_list = [bbpool.find(b, bbpool.pool) for b in icfg[bb.bb_name]]
    match bb.term:
        case term_mod.CallSite():
            fallbacks = next_fallback(bb, m)
            next_bb_list = [v for v in bb_list if v not in fallbacks]
        case _:
            next_bb_list = bb_list
    if next_bb_list:
        return Ctxt.apply(bb, next_bb_list, ctxt, mem)
    fallbacks = next_fallback(bb, m)
    return [(v, ctxt) for v in fallbacks]


def pp(g: dict) -> str:
    out = ""
    for k in g:
        out += f"{k} -> "
        for s in g[k]:
            out += f"{s} ,"
        out += "\n"
    return out
