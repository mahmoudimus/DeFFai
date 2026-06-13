"""Lift an LLVM module into the CaLLi IR. Port of src/transform/transform.ml.

The only LLVM-reading layer (read-only). Uses llvmlite structured queries
(opcode, value_kind, TypeKind) plus the `deffai.util.util` text parsers over
`value_text`. Populates the global `bbpool.pool` as a side effect, like the OCaml.

Block names use `block.name` (fallback `"entry"`) rather than re-parsing the
printed label — cleaner and internally consistent. See docs/port-notes.md.
"""
from __future__ import annotations

import re
from dataclasses import replace

from deffai import llvm_read as L
from deffai.llvm_read import ValueKind
from deffai.util import util
from deffai.ir import bbpool
from deffai.ir import type_ as T
from deffai.ir import expr as expr_mod
from deffai.ir import inst as inst_mod
from deffai.ir import term as term_mod
from deffai.ir.basicblock import Basicblock
from deffai.ir.expr import Expr, ConstInt, ConstFP, Name, Void, Undef, TypedVar
from deffai.ir.function_ import Function
from deffai.ir.global_ import Global
from deffai.ir.metadata import Empty
from deffai.ir.module_ import Module
from deffai.ir.op import Op
from deffai.ir.cond import Cond
from deffai.ir.stmt import Stmt
from deffai.transform import transform_meta


_BINOP = {
    "add": Op.Add, "fadd": Op.FAdd, "sub": Op.Sub, "fsub": Op.FSub,
    "mul": Op.Mul, "fmul": Op.FMul, "sdiv": Op.SDiv, "udiv": Op.UDiv,
    "fdiv": Op.FDiv, "srem": Op.SRem, "urem": Op.URem, "frem": Op.FRem,
    "shl": Op.Shl, "lshr": Op.LShr, "ashr": Op.AShr, "and": Op.And,
    "or": Op.Or, "xor": Op.Xor,
}

_COND = {
    "eq": Cond.Eq, "ne": Cond.Ne, "ugt": Cond.Ugt, "ult": Cond.Ult,
    "sgt": Cond.Sgt, "sge": Cond.Sge, "slt": Cond.Slt, "sle": Cond.Sle,
    "uge": Cond.Uge, "ule": Cond.Ule,
}

_ICMP_PRED = re.compile(r"icmp\s+(?:\w+\s+)*?(eq|ne|ugt|uge|ult|ule|sgt|sge|slt|sle)\b")


def _bbname(block_or_op) -> str:
    # Parse the label from the printed text (faithful to OCaml get_bbname): handles
    # NAMED blocks ("entry:", "dispatch:") AND unnamed/numbered -O0 blocks ("8:",
    # "10:") consistently, where llvmlite's `.name` is "" and would collide.
    return util.get_bbname(L.value_text(block_or_op))


def transform_cond(instr) -> Cond:
    m = _ICMP_PRED.search(L.value_text(instr))
    if m is None:
        raise ValueError("transform cond error")
    return _COND[m.group(1)]


def transform_lltype(t) -> T.Type:
    kind = t.type_kind.name
    if kind == "integer":
        return T.Integer(t.type_width)
    if kind == "pointer":
        return T.Pointer(T.Void)          # opaque pointer; element irrelevant
    if kind in ("vector", "scalable_vector"):
        els = list(t.elements)
        elem = transform_lltype(els[0]) if els else T.Void
        return T.Vector(t.element_count, elem)
    if kind == "label":
        return T.Label
    if kind == "float":
        return T.Float
    if kind == "array":
        els = list(t.elements)
        elem = transform_lltype(els[0]) if els else T.Void
        return T.Array(t.element_count, elem)
    if kind in ("void", "half"):
        return T.Void
    return Undef  # double, struct, ... -> Undef (matches the OCaml `_` arm)


def transform_expr_type(v) -> T.Type:
    return transform_lltype(v.type)


def transform_e(e, func_name: str) -> Expr:
    ty = transform_lltype(e.type)
    if ty == T.Void:
        return Void(T.Void)
    text = L.value_text(e)
    kind = e.value_kind
    if kind == ValueKind.constant_int:
        return ConstInt(ty, util.get_int(text))
    if kind == ValueKind.constant_fp:
        return ConstFP(util.get_type(text), util.get_float(text))
    if kind == ValueKind.global_variable:
        return Name(TypedVar(ty, util.get_name(text)))
    if kind == ValueKind.basic_block:
        return Name(TypedVar(ty, func_name + "#" + _bbname(e)))
    if kind == ValueKind.constant_expr:
        return Undef
    return Name(TypedVar(ty, func_name + util.get_name(text)))


def transform_binop(opcode: str) -> Op:
    if opcode not in _BINOP:
        raise ValueError("Not a OP")
    return _BINOP[opcode]


def transform_instr(instr, func_name: str):
    op = L.opcode(instr)
    ops = L.operands(instr)
    if op in _BINOP:
        return inst_mod.BinaryOp(
            name=func_name + util.get_name(L.value_text(instr)),
            op=transform_binop(op),
            operand0=transform_e(ops[0], func_name),
            operand1=transform_e(ops[1], func_name),
            ty=transform_expr_type(ops[1]),
        )
    if op == "alloca":
        return inst_mod.Alloc(
            name=func_name + util.get_name(L.value_text(instr)),
            ty=transform_expr_type(instr),
        )
    if op == "store":
        op1_name = util.get_name(L.value_text(ops[1]))
        n = op1_name if util.is_global(op1_name) else func_name + op1_name
        return inst_mod.Store(
            operand=transform_e(ops[0], func_name),
            name=n,
            ty=transform_expr_type(ops[1]),
        )
    if op == "load":
        return inst_mod.Load(
            name=func_name + util.get_name(L.value_text(instr)),
            operand=transform_e(ops[0], func_name),
            ty=transform_expr_type(instr),
        )
    if op == "icmp":
        return inst_mod.ICmp(
            name=func_name + util.get_name(L.value_text(instr)),
            cond=transform_cond(instr),
            operand0=transform_e(ops[0], func_name),
            operand1=transform_e(ops[1], func_name),
            ty=transform_expr_type(instr),
        )
    if op == "select":
        return inst_mod.Select(
            name=func_name + util.get_name(L.value_text(instr)),
            cond=transform_e(ops[0], func_name),
            operand0=transform_e(ops[1], func_name),
            operand1=transform_e(ops[2], func_name),
            ty=transform_expr_type(ops[1]),
        )
    if op == "call":
        n = len(ops)
        args = [] if n == 1 else [transform_e(ops[i], func_name) for i in range(n - 1)]
        return inst_mod.Call(
            name=func_name + util.get_name(L.value_text(instr)),
            callee=util.get_fname(L.value_text(ops[n - 1])),
            args=tuple(args),
            ty=transform_expr_type(instr),
        )
    if op == "zext":
        return inst_mod.Zext(name=func_name + util.get_name(L.value_text(instr)),
                             operand=transform_e(ops[0], func_name),
                             ty=transform_expr_type(instr))
    if op == "sext":
        return inst_mod.Sext(name=func_name + util.get_name(L.value_text(instr)),
                             operand=transform_e(ops[0], func_name),
                             ty=transform_expr_type(instr))
    if op == "trunc":
        return inst_mod.Trunc(name=func_name + util.get_name(L.value_text(instr)),
                              operand=transform_e(ops[0], func_name),
                              ty=transform_expr_type(instr))
    return inst_mod.Other


def transform_term(term, func_name: str, bb_name: str):
    op = L.opcode(term)
    ops = L.operands(term)
    if op == "br":
        if len(ops) == 3:   # conditional: operands = [cond, false, true]
            return term_mod.CondBr(
                bb_name=bb_name,
                cond=transform_e(ops[0], func_name),
                succ0=transform_e(ops[2], func_name),
                succ1=transform_e(ops[1], func_name),
            )
        return term_mod.Br(bb_name=bb_name, succ=transform_e(ops[0], func_name))
    if op == "ret":
        ret = transform_e(ops[0], func_name) if ops else Void(T.Void)
        return term_mod.Ret(bb_name=bb_name, ret=ret)
    if op == "switch":
        # operands = [cond, default, val1, dest1, val2, dest2, ...]
        ncases = (len(ops) - 2) // 2
        succ = tuple(
            (transform_e(ops[(n + 1) * 2], func_name),
             transform_e(ops[(n + 1) * 2 + 1], func_name))
            for n in range(ncases)
        )
        return term_mod.Switch(
            bb_name=bb_name,
            cond=transform_e(ops[0], func_name),
            default_succ=transform_e(ops[1], func_name),
            succ=succ,
        )
    return term_mod.Other


def _successors(term, func_name: str) -> list:
    op = L.opcode(term)
    ops = L.operands(term)
    if op == "br":
        if len(ops) == 3:   # [cond, false, true] -> successors [true, false]
            return [func_name + "#" + _bbname(ops[2]), func_name + "#" + _bbname(ops[1])]
        return [func_name + "#" + _bbname(ops[0])]
    if op == "ret":
        return [func_name + "#exit"]
    if op == "switch":     # successors [default, dest1, dest2, ...]
        out = [func_name + "#" + _bbname(ops[1])]
        out += [func_name + "#" + _bbname(ops[i]) for i in range(3, len(ops), 2)]
        return out
    return []


def transform_bb(block, func_name: str) -> Basicblock:
    bb_name = func_name + "#" + _bbname(block)
    instrs = list(block.instructions)
    stmts = []
    index = 0
    for lli in instrs:
        if L.opcode(lli) in ("br", "ret", "switch"):
            continue
        stmts.append(Stmt(bb_name=bb_name, index=index,
                          inst=transform_instr(lli, func_name), loc=None))
        index += 1
    term = transform_term(instrs[-1], func_name, bb_name)
    return Basicblock(func_name=func_name, bb_name=bb_name, stmts=tuple(stmts),
                      term=term, loc=_bbname(block))


def transform_bbpool(llf) -> None:
    func_name = util.get_fname(L.value_text(llf))
    for block in llf.blocks:
        bb = transform_bb(block, func_name)
        bbpool.pool = bbpool.add(func_name + "#" + _bbname(block), bb, bbpool.pool)
    exit_name = func_name + "#exit"
    exit_bb = Basicblock(func_name=func_name, bb_name=exit_name, stmts=(),
                         term=term_mod.Exit(exit_name), loc="")
    bbpool.pool = bbpool.add(exit_name, exit_bb, bbpool.pool)


def transform_cfg(llf) -> dict:
    func_name = util.get_fname(L.value_text(llf))
    cfg = {}
    for block in llf.blocks:
        bb_name = func_name + "#" + _bbname(block)
        term = list(block.instructions)[-1]
        cfg[bb_name] = _successors(term, func_name)
    cfg[func_name + "#exit"] = []
    return cfg


def transform_func(llf) -> Function:
    func_name = util.get_fname(L.value_text(llf))
    transform_bbpool(llf)
    cfg = transform_cfg(llf)
    blocks = list(llf.blocks)
    entry_name = "" if not blocks else func_name + "#" + _bbname(blocks[0])
    params = tuple(transform_e(arg, func_name) for arg in llf.arguments)
    func = Function(function_name=func_name, cfg=cfg, params=params,
                    metadata=Empty, entry=entry_name)
    meta = transform_meta.make_alias(func)
    return replace(func, metadata=meta)


_GLOBAL_INIT = re.compile(r"(?:global|constant)\s+i(\d+)\s+(-?\d+|true|false)")


def _global_init(g) -> Expr:
    m = _GLOBAL_INIT.search(L.value_text(g))
    if m:
        width = int(m.group(1))
        v = m.group(2)
        val = 1 if v == "true" else 0 if v == "false" else int(v)
        return ConstInt(T.Integer(width), val)
    return Undef


def transform_module(llm) -> Module:
    glist = []
    for g in llm.global_variables:
        glist.append(Global(name=util.get_name(L.value_text(g)),
                            ty=transform_expr_type(g),
                            value=_global_init(g)))
    function_map = {}
    for func in llm.functions:
        f = transform_func(func)
        function_map[f.function_name] = f
    return Module(function_map=function_map, globals=tuple(glist))
