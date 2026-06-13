"""Prune statements unrelated to the FLA dispatcher variable. Port of
src/transform/transform4.ml.

Seeds the FLA-variable set `s` from switch-condition variables, propagates it to
a fixpoint over def/use edges, then rewrites every statement whose result isn't
in `s` to `Other` and every non-`Switch` terminator to `Other` (only the
dispatcher switch routes contexts). `s` is a module-level global (the OCaml ref).
"""
from __future__ import annotations

from dataclasses import replace

from deffai.ir import bbpool
from deffai.ir import inst as I
from deffai.ir import term as term_mod
from deffai.ir.expr import Name


s: set = set()


def reset() -> None:
    global s
    s = set()


def add_ctxt_var(f) -> None:
    for bb_name in f.cfg:
        bb = bbpool.find(bb_name, bbpool.pool)
        match bb.term:
            case term_mod.Switch(cond=cond):
                match cond:
                    case Name(var=var):
                        s.add(var.name)
                    case _:
                        pass
            case _:
                pass


def _prop(name: str, e) -> None:
    if isinstance(e, Name):
        nm = e.var.name
        if nm in s:
            s.add(name)
        if name in s:
            s.add(nm)


def collect_fla_vars(f) -> None:
    while True:
        prev = set(s)
        for bb_name in f.cfg:
            bb = bbpool.find(bb_name, bbpool.pool)
            for stmt in bb.stmts:
                match stmt.inst:
                    case (I.ICmp(name=name, operand0=o0, operand1=o1)
                          | I.Select(name=name, operand0=o0, operand1=o1)
                          | I.BinaryOp(name=name, operand0=o0, operand1=o1)):
                        _prop(name, o0)
                        _prop(name, o1)
                    case (I.Trunc(name=name, operand=op)
                          | I.Sext(name=name, operand=op)
                          | I.Zext(name=name, operand=op)
                          | I.Store(name=name, operand=op)
                          | I.Load(name=name, operand=op)):
                        _prop(name, op)
                    case _:
                        pass
        if prev == s:
            break


def prune_unused_stmts(f) -> None:
    for bb_name in f.cfg:
        bb = bbpool.find(bb_name, bbpool.pool)
        pruned_stmts = []
        for stmt in bb.stmts:
            match stmt.inst:
                case (I.ICmp(name=name) | I.Select(name=name) | I.BinaryOp(name=name)
                      | I.Trunc(name=name) | I.Sext(name=name) | I.Zext(name=name)
                      | I.Alloc(name=name) | I.Store(name=name) | I.Load(name=name)):
                    pruned_inst = stmt.inst if name in s else I.Other
                case _:
                    pruned_inst = stmt.inst
            pruned_stmts.append(replace(stmt, inst=pruned_inst))
        match bb.term:
            case term_mod.Switch():
                pruned_term = bb.term
            case _:
                pruned_term = term_mod.Other
        pruned_bb = replace(bb, stmts=tuple(pruned_stmts), term=pruned_term)
        bbpool.pool = bbpool.add(bb_name, pruned_bb, bbpool.pool)


def transform_func_fla(f, var) -> None:
    add_ctxt_var(f)
    collect_fla_vars(f)
    prune_unused_stmts(f)


def transform_fla(m, var):
    for _name, fn in m.function_map.items():
        transform_func_fla(fn, var)
    return m
