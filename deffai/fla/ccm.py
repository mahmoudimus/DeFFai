"""Context-Call Map. Port of transformer/ccm.ml (`Make(AbsMem)(Summary)`).

For each recovered context, builds the sub-CFG (keyed by LLVM block names = the
`loc` field) of blocks live in that context. `s`/`ccm_`/`pool` are module-level
globals (the OCaml refs); `pool` is the un-pruned bbpool passed to `make`, while
`Bbpool.find_bb` uses the global (pruned) pool — matching the OCaml.
"""
from __future__ import annotations

from deffai.analyzer import states as Summary
from deffai.fla import flactxt
from deffai.fla.abs_memory import AbstractMemory as AbsMem, MemBot
from deffai.ir import bbpool
from deffai.ir import cfg as cfg_mod
from deffai.ir import term as term_mod


# module-level globals
s: set = set()
ccm_: dict = {}        # FlaCtxt -> cfg (the OCaml ccm')
pool: dict = {}        # un-pruned bbpool


def reset() -> None:
    global s, ccm_, pool
    s = set()
    ccm_ = {}
    pool = {}


def get_ctxts(f, summary) -> set:
    def visit(bb_name, _):
        bb = bbpool.find_bb(bb_name)
        if Summary.mem_(bb, summary):
            ctxt_m = Summary.find(bb, summary)
            for ctxt, m in ctxt_m.items():
                if AbsMem.is_bot(m):
                    continue
                s.add(ctxt)
    cfg_mod.iter(visit, f.cfg)
    s.add(flactxt.empty())
    return s


def find_(c):
    return ccm_[c]


def find_bb_with_ctxt(f, c, summary) -> None:
    subcfg = cfg_mod.empty()

    def fold_fn(bb_name, _, subcfg):
        bb = bbpool.find_bb(bb_name)
        llvm_bb_name = bb.loc
        if (Summary.mem_(bb, summary)
                and c in Summary.find(bb, summary)
                and Summary.find(bb, summary)[c] is not MemBot
                and llvm_bb_name != ""):
            bb = bbpool.find_bb_from_pool(bb_name, pool)
            match bb.term:
                case term_mod.Switch():
                    succs = []
                case _:
                    succs = []
                    for succ in cfg_mod.find(bb_name, f.cfg):
                        sbb = bbpool.find_bb(succ)
                        succs.append(sbb.loc)
            subcfg = cfg_mod.add(llvm_bb_name, succs, subcfg)
        return subcfg

    subcfg = cfg_mod.fold(fold_fn, f.cfg, subcfg)
    ccm_[c] = subcfg


def make_subcfg(f, c) -> None:
    orig = find_(c)
    new = cfg_mod.map(lambda succs: [x for x in succs if cfg_mod.mem(x, orig)], orig)
    ccm_[c] = new


def make_ccm(f, f_prune, summary) -> None:
    for c in get_ctxts(f, summary):
        find_bb_with_ctxt(f, c, summary)
        make_subcfg(f, c)


def make(f, f_prune, summary, p) -> None:
    global pool
    pool = p
    make_ccm(f, f_prune, summary)


def pp_() -> str:
    out = "<CCM'>\n"
    for c, succs in ccm_.items():
        out += f"{flactxt.pp(c)} : "
        out += f"{cfg_mod.pp(succs)}\n"
    return out
