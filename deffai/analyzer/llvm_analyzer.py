"""Worklist abstract-interpretation fixpoint. Port of the active `analyze` loop
in src/analyzer/llvmAnalyzer.ml (`Make(AbsVal)(AbsMem)(Ctxt)(States)(TF)`,
collapsed to the FLA binding).

Module-level globals `llmodule`/`icfg`/`summary` mirror the OCaml refs; `summary`
(updated with each block's *pre-transfer* joined memory) is what CCM/CTG consume.
The worklist is a FIFO list. The OCaml `bb != entry` is physical inequality
(`bb is not entry`) and `mem = AbsMem.empty` is structural.
"""
from __future__ import annotations

from deffai.analyzer import icfg as Icfg
from deffai.analyzer import states as States
from deffai.fla import flactxt as Ctxt
from deffai.fla import tf as TF
from deffai.fla.abs_memory import AbstractMemory as AbsMem, MemBot
from deffai.ir import bbpool


class LoopCounter:
    lc: dict = {}
    max_count: int = 0
    min: int = 1000
    max: int = 0

    @classmethod
    def reset(cls) -> None:
        cls.lc = {}
        cls.max_count = 0
        cls.min = 1000
        cls.max = 0

    @classmethod
    def set_max_count(cls, i: int) -> None:
        cls.max_count = i

    @classmethod
    def find_min_max_value(cls):
        acc1, acc2 = 0, 100
        for v in cls.lc.values():
            acc1 = max(v, acc1)
            acc2 = min(v, acc2)
        return acc1, acc2

    @classmethod
    def mem(cls, bb_ctxt) -> bool:
        return bb_ctxt in cls.lc

    @classmethod
    def find(cls, bb_ctxt) -> int:
        return cls.lc[bb_ctxt]

    @classmethod
    def update(cls, bb_ctxt) -> None:
        cls.lc[bb_ctxt] = cls.lc.get(bb_ctxt, 0) + 1

    @classmethod
    def widen(cls, bb_ctxt) -> bool:
        return cls.lc[bb_ctxt] > cls.max_count


# module-level refs
llmodule: dict = {}
icfg: dict = {}
summary: dict = {}


def reset() -> None:
    global llmodule, icfg, summary
    llmodule = {}
    icfg = {}
    summary = {}
    LoopCounter.reset()


def analyze(entry, states: dict) -> dict:
    global summary
    wl = [(entry, Ctxt.empty())]
    while wl:
        bb, ctxt = wl[0]
        wl = wl[1:]
        preds = Icfg.preds_intra(bb, icfg, llmodule)
        mem = AbsMem.empty()
        for pred_bb in preds:
            m = States.find_mem_option((pred_bb, ctxt), states)
            if m is not None:
                mem = AbsMem.join(m, mem)
        if bb is not entry and mem == AbsMem.empty():
            mem = MemBot
        summary = States.update((bb, ctxt), mem, summary)
        mem = TF.transfer(bb, mem)
        nxt = Icfg.next_intra(bb, ctxt, mem, icfg, llmodule)
        for (succ, sctxt) in nxt:
            prev = States.find_mem_option((bb, sctxt), states)
            if prev is not None:
                if AbsMem.le(mem, prev):
                    pass
                else:
                    LoopCounter.update((bb, sctxt))
                    joined = AbsMem.join(prev, mem)
                    if LoopCounter.widen((bb, sctxt)):
                        widen_mem = AbsMem.widen(prev, joined)
                    else:
                        widen_mem = joined
                    wl = wl + [(succ, sctxt)]
                    states = States.update((bb, sctxt), widen_mem, states)
            else:
                if mem is not MemBot:
                    wl = wl + [(succ, sctxt)]
                states = States.update((bb, sctxt), mem, states)
    return states


def init(llm) -> object:
    """Initialise llmodule + icfg from a Module record; returns the globals memory."""
    global llmodule, icfg
    llmodule = llm.function_map
    icfg = Icfg.make(llm.function_map)
    mem = AbsMem.empty()
    for g in llm.globals:
        mem = TF.abs_interp_global(g, mem)
    return mem
