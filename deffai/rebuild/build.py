"""De-flattened function reconstruction. Port of transformer/transformer.ml's
`transform` (add_block / gen-kill / in-out fixpoint / set_use / set_terms),
adapted to llvmlite.ir.

Because llvmlite.ir bakes operands at construction (post-hoc operand mutation is
not rendered), we cannot do the OCaml's clone-then-fix-up. Instead we:

  1. add_block  — walk CTG/sub-CFG, create one ir.Block per (ctxt, bb), record
                  clone slots (gen/all_defs) and pred/next edges. No IR emitted.
  2. reaching definitions (gen/kill, in/out fixpoint) over clone-ids.
  3. plan PHIs — for each use whose operand has >1 reaching defs, plan a phi at
                  find_phi_loc(use) (the nearest >=2-pred ancestor).
  4. emit (reverse-postorder so a single dominating def is built before its use;
     planned phis are created empty at block entry first), resolving each operand
     to its reaching def / same-block def / phi / new arg / constant / global.
  5. fill phi incomings — one per predecessor of the phi block (the clone in that
     pred's reaching `out`, or a typed undef) so the phi is always verifier-valid.
  6. set terminators per sub-CFG out-degree + CTG, using each dispatcher block's
     own original switch condition.

Identity: original instructions are keyed by a stable id (rebuild.origfn);
operands resolve by SSA name. clone-id = (ctxt, bb, orig_id). Context sets from
the CTG are sorted by a stable key so output is deterministic.
"""
from __future__ import annotations

import llvmlite.ir as ir

from deffai.fla import ccm, ctg, flactxt
from deffai.fla import fla_analyzer
from deffai.fla.flactxt import Cond
from deffai.ir import cfg as cfg_mod
from deffai.rebuild import ir_emit, origfn, state

# Opcodes that produce a value-def (the OCaml clone_bb def set).
_DEF_OPCODES = {
    "add", "fadd", "sub", "fsub", "mul", "fmul", "udiv", "sdiv", "fdiv",
    "urem", "srem", "frem", "shl", "lshr", "ashr", "and", "or", "xor",
    "alloca", "load", "getelementptr", "trunc", "zext", "sext", "fptoui",
    "fptosi", "uitofp", "sitofp", "fptrunc", "fpext", "ptrtoint", "inttoptr",
    "bitcast", "icmp", "fcmp", "phi", "call", "select", "extractelement",
    "insertelement", "shufflevector", "extractvalue", "insertvalue",
}

_TERMINATORS = {"br", "ret", "switch", "unreachable", "indirectbr", "resume"}


# module-level handles set by rebuild()
_orig: origfn.OrigFn = None          # the original function index
_id_to_def: dict = {}                # orig instruction id -> OrigInstr
_arg_by_name: dict = {}              # orig arg SSA name -> new ir.Argument
_global_cache: dict = {}             # global name -> ir.GlobalVariable (external decl)
_phi_needed: set = set()             # {(ploc, orig_id)} phis to materialize
_phi_value: dict = {}                # (ploc, orig_id) -> ir.PhiInstr


def _ctxt_str(ctxt) -> str:
    return flactxt.pp(ctxt)


def _entry_of(ctxt) -> str:
    return cfg_mod.entry(ccm.ccm_[ctxt])


def _ctxt_sort_key(ctxt):
    """Stable, deterministic ordering key for a context (independent of set hash
    order and of flactxt.pp's label state)."""
    out = []
    for frame in ctxt.frames:
        out.append(tuple((k, elt.s if isinstance(elt, Cond) else "empty")
                         for k, elt in frame))
    return tuple(out)


def _sorted_ctxts(ctxts):
    return sorted(ctxts, key=_ctxt_sort_key)


# --------------------------------------------------------------------------- #
# 1. add_block — build the (ctxt, bb) graph + clone slots
# --------------------------------------------------------------------------- #
def add_block(ctxt, bb_name: str) -> None:
    if (ctxt, bb_name) in state.visit2:
        return
    state.visit2.add((ctxt, bb_name))

    new_bb = state.function.append_basic_block(_ctxt_str(ctxt) + bb_name)
    state.bbname[(ctxt, bb_name)] = new_bb

    orig_bb = _orig.blocks_by_loc[bb_name]
    gen = set()
    for oi in orig_bb.instrs:
        if oi.opcode in _TERMINATORS:
            continue
        clone_id = (ctxt, bb_name, oi.id)
        if oi.opcode in _DEF_OPCODES:
            gen.add(clone_id)
            state.all_defs.setdefault(oi.id, set()).add(clone_id)
    state.gen[(ctxt, bb_name)] = gen

    term = orig_bb.terminator
    state.next_.setdefault((ctxt, bb_name), set())
    if term is not None and term.opcode == "switch":
        succ_ctxts = ctg.find_opt(ctxt)
        if succ_ctxts is None:
            raise ValueError(f"add_block: no CTG entry for context {ctxt!r}")
        for ctxt2 in _sorted_ctxts(succ_ctxts):
            entry2 = _entry_of(ctxt2)
            state.next_[(ctxt, bb_name)].add((ctxt2, entry2))
            state.pred.setdefault((ctxt2, entry2), set()).add((ctxt, bb_name))
            add_block(ctxt2, entry2)
    elif term is not None and term.opcode in ("ret", "unreachable"):
        pass  # no successors
    else:
        for succ in cfg_mod.find(bb_name, ccm.ccm_[ctxt]):
            state.next_[(ctxt, bb_name)].add((ctxt, succ))
            state.pred.setdefault((ctxt, succ), set()).add((ctxt, bb_name))
            add_block(ctxt, succ)


# --------------------------------------------------------------------------- #
# 2. reaching definitions
# --------------------------------------------------------------------------- #
def make_gen_kill() -> None:
    for node, gen in state.gen.items():
        kill = set()
        for clone_id in gen:
            orig_id = clone_id[2]
            kill |= state.all_defs.get(orig_id, set()) - {clone_id}
        state.kill[node] = kill


def make_in_out_fixpoint() -> None:
    for node in state.bbname:
        state.in_[node] = set()
        state.out[node] = set(state.gen.get(node, set()))
    changed = True
    while changed:
        changed = False
        for node in state.bbname:
            in_set = set()
            for p in state.pred.get(node, set()):
                in_set |= state.out.get(p, set())
            out_set = set(state.gen.get(node, set())) | (in_set - state.kill.get(node, set()))
            if in_set != state.in_[node] or out_set != state.out[node]:
                state.in_[node] = in_set
                state.out[node] = out_set
                changed = True


# --------------------------------------------------------------------------- #
# 3. plan PHIs
# --------------------------------------------------------------------------- #
def find_phi_loc(node):
    preds = state.pred.get(node, set())
    while len(preds) == 1:
        node = next(iter(preds))
        preds = state.pred.get(node, set())
    return node


def _reaching_defs(node, orig_id) -> set:
    return state.all_defs.get(orig_id, set()) & state.in_.get(node, set())


def plan_phis() -> None:
    for (ctxt, bb_name) in list(state.bbname):
        orig_bb = _orig.blocks_by_loc[bb_name]
        local = set()
        for oi in orig_bb.instrs:
            if oi.opcode in _TERMINATORS:
                continue
            for op in oi.operands:
                tag, key = origfn.classify_operand(op)
                if tag != "instr":
                    continue
                d = _orig.def_by_name.get(key)
                if d is None or d.id in local:
                    continue
                if len(_reaching_defs((ctxt, bb_name), d.id)) > 1:
                    ploc = find_phi_loc((ctxt, bb_name))
                    if len(state.pred.get(ploc, set())) >= 2:
                        _phi_needed.add((ploc, d.id))
            if oi.opcode in _DEF_OPCODES and oi.name:
                local.add(oi.id)


# --------------------------------------------------------------------------- #
# 4. emit (reverse postorder)
# --------------------------------------------------------------------------- #
def _rpo() -> list:
    order = []
    seen = set()
    start = (flactxt.empty(), _entry_of(flactxt.empty()))

    def dfs(n):
        seen.add(n)
        for s in sorted(state.next_.get(n, set()),
                        key=lambda x: (_ctxt_sort_key(x[0]), x[1])):
            if s not in seen:
                dfs(s)
        order.append(n)

    dfs(start)
    for n in state.bbname:                  # defensive: cover unreachable nodes
        if n not in seen:
            dfs(n)
    order.reverse()
    return order


def _declare_global(name: str):
    gv = _global_cache.get(name)
    if gv is None:
        gv = ir.GlobalVariable(state.module, ir.IntType(8), name)
        gv.linkage = "external"
        _global_cache[name] = gv
    return gv


def _resolve(node):
    ctxt, bb_name = node

    def resolve(op):
        tag, key = origfn.classify_operand(op)
        if tag == "arg":
            return _arg_by_name.get(key, ir.Constant(ir_emit.to_ir_type(op.type), ir.Undefined))
        if tag == "global":
            return _declare_global(key)
        if tag == "instr":
            d = _orig.def_by_name.get(key)
            if d is not None:
                same = (ctxt, bb_name, d.id)
                if same in state.newI:                       # same-block def / phi here
                    return state.newI[same]
                ploc = find_phi_loc(node)                     # phi at nearest merge
                if (ploc, d.id) in _phi_value:
                    return _phi_value[(ploc, d.id)]
                defs = _reaching_defs(node, d.id)             # single dominating def
                if len(defs) == 1:
                    only = next(iter(defs))
                    if only in state.newI:
                        return state.newI[only]
        return ir.Constant(ir_emit.to_ir_type(op.type), ir.Undefined)

    return resolve


def emit() -> None:
    for node in _rpo():
        ctxt, bb_name = node
        builder = ir.IRBuilder(state.bbname[node])

        # planned phis first, so they are values available to this block's instrs
        for (ploc, orig_id) in _phi_needed:
            if ploc == node and (ploc, orig_id) not in _phi_value:
                d = _id_to_def[orig_id]
                phi = builder.phi(ir_emit.to_ir_type(d.type))
                _phi_value[(ploc, orig_id)] = phi
                state.newI[(ctxt, bb_name, orig_id)] = phi

        resolve = _resolve(node)
        for oi in _orig.blocks_by_loc[bb_name].instrs:
            if oi.opcode in _TERMINATORS:
                continue
            val = ir_emit.emit_instr(builder, oi, resolve)
            if oi.opcode in _DEF_OPCODES and val is not None:
                state.newI[(ctxt, bb_name, oi.id)] = val


def fill_phis() -> None:
    for (ploc, orig_id), phi in _phi_value.items():
        preds = sorted(state.pred.get(ploc, set()),
                       key=lambda x: (_ctxt_sort_key(x[0]), x[1]))
        clones = state.all_defs.get(orig_id, set())
        for p in preds:                       # exactly one incoming per predecessor
            cand = [c for c in clones if c in state.out.get(p, set()) and c in state.newI]
            value = state.newI[cand[0]] if cand else ir.Constant(phi.type, ir.Undefined)
            phi.add_incoming(value, state.bbname[p])


# --------------------------------------------------------------------------- #
# 5. set_terms — rewire terminators
# --------------------------------------------------------------------------- #
def set_terms() -> None:
    state.visit.clear()

    def go(ctxt):
        state.visit.add(ctxt)
        subcfg = ccm.ccm_[ctxt]
        for bb_name, succs in subcfg.items():
            node = (ctxt, bb_name)
            if node not in state.bbname:
                continue
            builder = ir.IRBuilder(state.bbname[node])
            orig_term = _orig.blocks_by_loc[bb_name].terminator
            if len(succs) == 0:
                _set_leaf_terminator(builder, ctxt, bb_name, orig_term)
            elif len(succs) == 1:
                builder.branch(state.bbname[(ctxt, succs[0])])
            elif len(succs) == 2:
                cond = _resolve((ctxt, bb_name))(orig_term.operands[0])
                builder.cbranch(cond, state.bbname[(ctxt, succs[0])],
                                state.bbname[(ctxt, succs[1])])
            else:
                raise ValueError("set_terms: >2 sub-cfg successors")
        for c2 in _sorted_ctxts(ctg.find_opt(ctxt) or set()):
            if c2 not in state.visit:
                go(c2)

    go(flactxt.empty())


def _set_leaf_terminator(builder, ctxt, bb_name, orig_term) -> None:
    if orig_term is None or orig_term.opcode == "ret":
        if orig_term is not None and orig_term.operands:
            builder.ret(_resolve((ctxt, bb_name))(orig_term.operands[0]))
        else:
            builder.ret_void()
        return
    if orig_term.opcode != "switch":
        builder.unreachable()
        return

    next_ctxts = _sorted_ctxts(ctg.find_opt(ctxt) or set())
    n = len(next_ctxts)
    if n == 0:
        builder.unreachable()
        return
    if n == 1:
        c0 = next_ctxts[0]
        builder.branch(state.bbname[(c0, _entry_of(c0))])
        return

    # condition = this dispatcher block's own switch variable
    cond_v = _resolve((ctxt, bb_name))(orig_term.operands[0])
    if n == 2:
        c0, c1 = next_ctxts[0], next_ctxts[1]
        case_val = ir.Constant(cond_v.type, flactxt.get_value(c0))
        icmp = builder.icmp_signed("==", cond_v, case_val)
        builder.cbranch(icmp,
                        state.bbname[(c0, _entry_of(c0))],
                        state.bbname[(c1, _entry_of(c1))])
        return
    # n > 2 -> switch (default = the is_default context, else the first)
    default_c = next((c for c in next_ctxts if flactxt.is_default(c)), next_ctxts[0])
    case_ctxts = [c for c in next_ctxts if c is not default_c]
    vals = [flactxt.get_value(c) for c in case_ctxts]
    if len(set(vals)) != len(vals):
        raise ValueError(
            f"rebuild: dispatcher produced duplicate switch case values {sorted(vals)} "
            f"— the CTG is over-approximate at k={flactxt.size} (it cannot tell nested "
            f"dispatchers apart). Retry with a larger k (k >= dispatcher nesting depth)."
        )
    sw = builder.switch(cond_v, state.bbname[(default_c, _entry_of(default_c))])
    for c, v in zip(case_ctxts, vals):
        sw.add_case(ir.Constant(cond_v.type, v), state.bbname[(c, _entry_of(c))])


# --------------------------------------------------------------------------- #
# driver
# --------------------------------------------------------------------------- #
def rebuild(target_name: str, k: int, loop_threshold: int, state_var: str,
            llvm_module, dot_path: str = "ctg.dot") -> str:
    """Run Phase-1 analysis then rebuild the de-flattened function; return .ll text."""
    global _orig, _id_to_def, _arg_by_name, _global_cache, _phi_needed, _phi_value

    fla_analyzer.analyze(target_name, k, loop_threshold, state_var, llvm_module,
                         dot_path=dot_path)

    func_ref = _find_function(llvm_module, target_name)
    _orig = origfn.read_function(func_ref)
    _id_to_def = {}
    for blk in _orig.blocks_by_loc.values():
        for oi in blk.instrs:
            _id_to_def[oi.id] = oi

    state.reset()
    _phi_needed = set()
    _phi_value = {}
    _global_cache = {}

    mod = ir.Module(name="deflattened")
    arg_types = [ir_emit.to_ir_type(a.type) for a in _orig.args]
    fnty = ir.FunctionType(ir_emit.to_ir_type(_orig.return_type), arg_types)
    fn = ir.Function(mod, fnty, name=_orig.name)
    _arg_by_name = {origfn.value_name(a): fn.args[i] for i, a in enumerate(_orig.args)}
    state.module = mod
    state.function = fn

    empty = flactxt.empty()
    entry = _entry_of(empty)

    add_block(empty, entry)
    make_gen_kill()
    make_in_out_fixpoint()
    plan_phis()
    emit()
    fill_phis()
    set_terms()

    text = str(mod)
    import llvmlite.binding as llvm
    llvm.parse_assembly(text).verify()       # raises if invalid
    return text


def _find_function(llvm_module, target_name: str):
    last = None
    for f in llvm_module.functions:
        if f.name.startswith(target_name):
            last = f
    if last is None:
        raise ValueError(f"no function matching {target_name!r}")
    return last
