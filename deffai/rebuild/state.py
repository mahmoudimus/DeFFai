"""Shared, module-level rebuild state (the OCaml `ref` cells in transformer.ml).

Keys:
  ctxt        : a deffai.fla.flactxt.FlaCtxt (hashable)
  bb          : an LLVM block name (str; the original block's `loc`)
  clone_id    : the tuple (ctxt, bb, orig_id) identifying one cloned instruction
  orig_id     : an int id of an original instruction (from rebuild.origfn)

`reset()` clears everything between runs.
"""
from __future__ import annotations

# (ctxt, bb) -> ir.Block for the materialized (context, block) copy
bbname: dict = {}

# edge maps over (ctxt, bb) nodes
next_: dict = {}     # (ctxt, bb) -> set[(ctxt, bb)]
pred: dict = {}      # (ctxt, bb) -> set[(ctxt, bb)]

# reaching-definitions sets, elements are clone_ids = (ctxt, bb, orig_id)
gen: dict = {}       # (ctxt, bb) -> set[clone_id]
kill: dict = {}      # (ctxt, bb) -> set[clone_id]
in_: dict = {}       # (ctxt, bb) -> set[clone_id]
out: dict = {}       # (ctxt, bb) -> set[clone_id]

# clone bookkeeping
newI: dict = {}      # clone_id (ctxt, bb, orig_id) -> new ir.Value
all_defs: dict = {}  # orig_id -> set[clone_id]    (every clone of an orig instr)

# rewiring
condition: dict = {}  # ctxt -> original terminator OrigInstr (switch/cond br)

# traversal guards
visit: set = set()
visit2: set = set()

# the function/module being built
module = None        # llvmlite.ir.Module
function = None      # llvmlite.ir.Function

# fixpoint change flag (the OCaml `flag`)
flag: int = 0


def reset() -> None:
    global bbname, next_, pred, gen, kill, in_, out, newI, all_defs
    global condition, visit, visit2, module, function, flag
    bbname = {}
    next_ = {}
    pred = {}
    gen = {}
    kill = {}
    in_ = {}
    out = {}
    newI = {}
    all_defs = {}
    condition = {}
    visit = set()
    visit2 = set()
    module = None
    function = None
    flag = 0
