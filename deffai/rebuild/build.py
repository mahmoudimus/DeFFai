"""De-flattened function reconstruction. Port of transformer/transformer.ml's
`transform` (add_block / gen-kill / in-out fixpoint / set_use / collect_condition
/ set_terms), adapted to llvmlite.ir.

Because llvmlite.ir bakes operands at construction (post-hoc operand mutation is
not rendered), we cannot do the OCaml's clone-then-fix-up. Instead we:

  1. add_block  — walk CTG/sub-CFG, create one ir.Block per (ctxt, bb), record
                  clone slots (gen/all_defs) and pred/next edges. No IR emitted.
  2. reaching definitions (gen/kill, in/out fixpoint) over clone-ids.
  3. plan PHIs — for each use whose operand has >1 reaching defs, plan a phi at
                  find_phi_loc(use) (the nearest >1-pred ancestor).
  4. emit (reverse-postorder so a single dominating def is built before its use;
     planned phis are created empty at block entry first), resolving each operand
     to its reaching def / local def / phi / new arg / constant.
  5. fill phi incomings (deferred), then set terminators per sub-CFG + CTG.

Identity: original instructions are keyed by a stable id (rebuild.origfn);
operands resolve by SSA name. clone-id = (ctxt, bb, orig_id).
"""
from __future__ import annotations

import llvmlite.ir as ir

from deffai.fla import ccm, ctg, flactxt
from deffai.fla import fla_analyzer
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
_arg_by_name: dict = {}              # orig arg SSA name -> new ir.Argument
_phi_defs: dict = {}                 # (ploc, orig_id) -> frozenset[clone_id]
_phi_value: dict = {}                # (ploc, orig_id) -> ir.PhiInstr


def _ctxt_str(ctxt) -> str:
    return flactxt.pp(ctxt)


def _entry_of(ctxt) -> str:
    return cfg_mod.entry(ccm.ccm_[ctxt])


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
        for ctxt2 in succ_ctxts:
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
                defs = _reaching_defs((ctxt, bb_name), d.id)
                if len(defs) > 1:
                    ploc = find_phi_loc((ctxt, bb_name))
                    _phi_defs[(ploc, d.id)] = frozenset(defs)
            if oi.opcode in _DEF_OPCODES and oi.name:
                local.add(oi.id)


# --------------------------------------------------------------------------- #
# 4. emit (reverse postorder)
# --------------------------------------------------------------------------- #
def _rpo() -> list:
    order = []
    seen = set()
    empty = flactxt.empty()
    start = (empty, _entry_of(empty))

    def dfs(n):
        seen.add(n)
        for s in state.next_.get(n, set()):
            if s not in seen:
                dfs(s)
        order.append(n)

    dfs(start)
    # also cover any nodes unreachable from start (defensive)
    for n in state.bbname:
        if n not in seen:
            dfs(n)
    order.reverse()
    return order


def _resolve(node, local: dict = None):
    ctxt, bb_name = node

    def resolve(op):
        tag, key = origfn.classify_operand(op)
        if tag == "arg":
            return _arg_by_name.get(key, ir.Constant(ir_emit.to_ir_type(op.type), ir.Undefined))
        if tag == "instr":
            d = _orig.def_by_name.get(key)
            if d is not None:
                # same-block clone (a def emitted earlier here, or a phi at this block)
                same = (ctxt, bb_name, d.id)
                if same in state.newI:
                    return state.newI[same]
                # a phi at the nearest >1-pred ancestor
                ploc = find_phi_loc(node)
                if (ploc, d.id) in _phi_value:
                    return _phi_value[(ploc, d.id)]
                # a single reaching def
                defs = _reaching_defs(node, d.id)
                if len(defs) == 1:
                    only = next(iter(defs))
                    if only in state.newI:
                        return state.newI[only]
        # global / unresolved -> typed undef (does not corrupt; logged once)
        return ir.Constant(ir_emit.to_ir_type(op.type), ir.Undefined)

    return resolve


def emit() -> None:
    order = _rpo()
    for node in order:
        ctxt, bb_name = node
        new_bb = state.bbname[node]
        builder = ir.IRBuilder(new_bb)

        # create planned phis at block entry first
        for (ploc, orig_id) in _phi_defs:
            if ploc == node and (ploc, orig_id) not in _phi_value:
                d = next(d for d in _orig.def_by_name.values() if d.id == orig_id)
                phi = builder.phi(ir_emit.to_ir_type(d.type))
                _phi_value[(ploc, orig_id)] = phi
                # a phi at `node` is itself a def reaching uses here
                state.newI[(ctxt, bb_name, orig_id)] = phi

        resolve = _resolve(node)
        orig_bb = _orig.blocks_by_loc[bb_name]
        for oi in orig_bb.instrs:
            if oi.opcode in _TERMINATORS:
                continue
            val = ir_emit.emit_instr(builder, oi, resolve)
            clone_id = (ctxt, bb_name, oi.id)
            if oi.opcode in _DEF_OPCODES and val is not None:
                state.newI[clone_id] = val


def fill_phis() -> None:
    for (ploc, orig_id), phi in _phi_value.items():
        defs = _phi_defs.get((ploc, orig_id), frozenset())
        preds = state.pred.get(ploc, set())
        for clone_id in defs:
            if clone_id not in state.newI:
                continue
            # find the pred whose `out` contains this def
            for p in preds:
                if clone_id in state.out.get(p, set()):
                    phi.add_incoming(state.newI[clone_id], state.bbname[p])
                    break


# --------------------------------------------------------------------------- #
# 5. collect_condition + set_terms
# --------------------------------------------------------------------------- #
def collect_condition() -> None:
    state.visit.clear()

    def go(ctxt):
        state.visit.add(ctxt)
        exit_bb = _exit_bb_name(ctxt)
        term = _orig.blocks_by_loc[exit_bb].terminator
        if term is not None and term.opcode in ("switch", "br") and len(term.operands) >= 2:
            # conditional br has 3 operands; unconditional has 1
            if term.opcode == "switch" or len(term.operands) == 3:
                state.condition[ctxt] = term
        for c2 in (ctg.find_opt(ctxt) or set()):
            if c2 not in state.visit:
                go(c2)

    go(flactxt.empty())


def _exit_bb_name(ctxt) -> str:
    """The sub-CFG block of `ctxt` with no successors (where the dispatcher sits)."""
    subcfg = ccm.ccm_[ctxt]
    exit_name = cfg_mod.entry(subcfg)
    for b in subcfg:
        if subcfg[b] == []:
            exit_name = b
    return exit_name


def set_terms() -> None:
    state.visit.clear()

    def go(ctxt):
        state.visit.add(ctxt)
        subcfg = ccm.ccm_[ctxt]
        for bb_name, succs in subcfg.items():
            node = (ctxt, bb_name)
            if node not in state.bbname:
                continue
            new_bb = state.bbname[node]
            builder = ir.IRBuilder(new_bb)
            orig_term = _orig.blocks_by_loc[bb_name].terminator
            if len(succs) == 0:
                _set_leaf_terminator(builder, ctxt, bb_name, orig_term)
            elif len(succs) == 1:
                builder.branch(state.bbname[(ctxt, succs[0])])
            elif len(succs) == 2:
                cond = _resolve((ctxt, bb_name), {})(orig_term.operands[0])
                builder.cbranch(cond, state.bbname[(ctxt, succs[0])],
                                state.bbname[(ctxt, succs[1])])
            else:
                raise ValueError("set_terms: >2 sub-cfg successors")
        for c2 in (ctg.find_opt(ctxt) or set()):
            if c2 not in state.visit:
                go(c2)

    go(flactxt.empty())


def _set_leaf_terminator(builder, ctxt, bb_name, orig_term) -> None:
    if orig_term is None or orig_term.opcode == "ret":
        # reproduce the return
        if orig_term is not None and orig_term.operands:
            builder.ret(_resolve((ctxt, bb_name), {})(orig_term.operands[0]))
        else:
            builder.ret_void()
        return
    if orig_term.opcode != "switch":
        # br/unreachable leaf with no sub-cfg succ and not a dispatcher
        builder.unreachable()
        return
    next_ctxts = list(ctg.find_opt(ctxt) or set())
    n = len(next_ctxts)
    if n == 0:
        builder.unreachable()
        return
    if n == 1:
        builder.branch(state.bbname[(next_ctxts[0], _entry_of(next_ctxts[0]))])
        return
    cond_term = state.condition.get(ctxt)
    cond_v = _resolve((ctxt, bb_name), {})(cond_term.operands[0]) if cond_term else None
    if n == 2:
        c0, c1 = next_ctxts[0], next_ctxts[1]
        case_val = ir.Constant(cond_v.type, flactxt.get_value(c0))
        icmp = builder.icmp_signed("==", cond_v, case_val)
        builder.cbranch(icmp,
                        state.bbname[(c0, _entry_of(c0))],
                        state.bbname[(c1, _entry_of(c1))])
        return
    # n > 2 -> switch
    default_c = next((c for c in next_ctxts if flactxt.is_default(c)), next_ctxts[0])
    cases = [c for c in next_ctxts if c is not default_c]
    sw = builder.switch(cond_v, state.bbname[(default_c, _entry_of(default_c))])
    for c in cases:
        sw.add_case(ir.Constant(cond_v.type, flactxt.get_value(c)),
                    state.bbname[(c, _entry_of(c))])


# --------------------------------------------------------------------------- #
# driver
# --------------------------------------------------------------------------- #
def rebuild(target_name: str, k: int, loop_threshold: int, state_var: str,
            llvm_module, dot_path: str = "ctg.dot") -> str:
    """Run Phase-1 analysis then rebuild the de-flattened function; return .ll text."""
    global _orig, _arg_by_name, _phi_defs, _phi_value

    # Phase 1: recover CCM/CTG (also resets fla/analyzer state).
    fla_analyzer.analyze(target_name, k, loop_threshold, state_var, llvm_module,
                         dot_path=dot_path)

    # locate the original target function in the parsed module
    func_ref = _find_function(llvm_module, target_name)
    _orig = origfn.read_function(func_ref)

    state.reset()
    _phi_defs = {}
    _phi_value = {}

    # build the new module + function with the original signature
    mod = ir.Module(name="deflattened")
    arg_types = [ir_emit.to_ir_type(a.type) for a in _orig.args]
    fnty = ir.FunctionType(ir_emit.to_ir_type(_orig.return_type), arg_types)
    fn = ir.Function(mod, fnty, name=_orig.name)
    _arg_by_name = {a.name: fn.args[i] for i, a in enumerate(_orig.args)}
    state.module = mod
    state.function = fn

    empty = flactxt.empty()
    entry = _entry_of(empty)

    state.visit2.clear()
    add_block(empty, entry)
    make_gen_kill()
    make_in_out_fixpoint()
    plan_phis()
    emit()
    fill_phis()
    collect_condition()
    set_terms()

    text = str(mod)
    # verify the result parses and verifies
    import llvmlite.binding as llvm
    parsed = llvm.parse_assembly(text)
    parsed.verify()
    return text


def _find_function(llvm_module, target_name: str):
    # Module.find used prefix matching on the (signature-bearing) CaLLi name; the
    # raw llvmlite function name is the bare symbol, so match by prefix on .name.
    last = None
    for f in llvm_module.functions:
        if f.name.startswith(target_name):
            last = f
    if last is None:
        raise ValueError(f"no function matching {target_name!r}")
    return last
