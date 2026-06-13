"""Context Transition Graph. Port of transformer/ctg.ml (`Make(Summary)`).

`ctg` maps a context to the set of contexts that can follow it. `c` follows
`ctxt` iff `c` is `ctxt` with one more frame pushed (bounded by `flactxt.size`):
when `len(ctxt) < size`, `tail(c) == ctxt`; otherwise `tail(c) == pop_back(ctxt)`.
"""
from __future__ import annotations

from deffai.analyzer import states as Summary
from deffai.fla import flactxt
from deffai.fla.abs_memory import AbstractMemory as AbsMem
from deffai.ir import bbpool
from deffai.ir import cfg as cfg_mod


# module-level globals
ctg: dict = {}          # FlaCtxt -> set[FlaCtxt]
contexts: set = set()
visit: set = set()


def reset() -> None:
    global ctg, contexts, visit
    ctg = {}
    contexts = set()
    visit = set()


def find(c):
    return ctg[c]


def find_opt(c):
    return ctg.get(c)


def get_ctxts(f, s) -> None:
    def visit_fn(bb_name, _):
        bb = bbpool.find_bb(bb_name)
        if Summary.mem_(bb, s):
            ctxt_m = Summary.find(bb, s)
            for ctxt, m in ctxt_m.items():
                if AbsMem.is_bot(m):
                    continue
                contexts.add(ctxt)
    cfg_mod.iter(visit_fn, f.cfg)
    contexts.add(flactxt.empty())


def make_ctg() -> None:
    for ctxt in contexts:
        nexts = set()
        for c in contexts:
            if len(ctxt.frames) < flactxt.size:
                if c.frames and c.frames[1:] == ctxt.frames:
                    nexts.add(c)
            else:
                if c.frames and ctxt.frames[:-1] == c.frames[1:]:
                    nexts.add(c)
        if nexts:
            ctg[ctxt] = nexts


def pred(ctxt, ctg_: dict) -> list:
    acc = []
    for ctxt2, st in ctg_.items():
        if ctxt in st:
            acc.insert(0, ctxt2)
    return acc


def pp_ctxtset(st: set) -> str:
    return "{" + "".join(f"{flactxt.pp(c)} " for c in st) + "}"


def pp() -> str:
    out = "<CTG>\n"
    for c, st in ctg.items():
        out += f"{flactxt.pp(c)} : {pp_ctxtset(st)}\n"
    return out


def _add_blocks(lines: list, ctxt) -> None:
    visit.add(ctxt)
    ctxt_str = flactxt.pp(ctxt)
    st = find_opt(ctxt)
    if st is not None:
        for ctxt2 in st:
            ctxt_str2 = flactxt.pp(ctxt2)
            lines.append(f'  "{ctxt_str}" -> "{ctxt_str2}";\n')
            if ctxt2 not in visit:
                _add_blocks(lines, ctxt2)


def to_dot_string() -> str:
    lines = ["digraph G {\n"]
    _add_blocks(lines, flactxt.empty())
    lines.append("}\n")
    return "".join(lines)


def ctg_to_dot(path: str = "ctg.dot") -> None:
    with open(path, "w") as oc:
        oc.write(to_dot_string())


def make(f, s, dot_path: str = "ctg.dot") -> None:
    get_ctxts(f, s)
    make_ctg()
    ctg_to_dot(dot_path)
