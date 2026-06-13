"""Build metadata aliases (Load -> pointer, ICmp -> predicate). Port of
src/transform/transform_meta.ml. Pulled in with the lifter because
`transform.transform_func` calls `make_alias` at lift time.
"""
from __future__ import annotations

from deffai.ir import bbpool
from deffai.ir import cfg as cfg_mod
from deffai.ir import inst as inst_mod
from deffai.ir import metadata as meta_mod
from deffai.ir.expr import Name


def calc_name(e):
    match e:
        case Name(var=var):
            return var.name
        case _:
            return None


def calc_alias(stmt):
    match stmt.inst:
        case inst_mod.Load(name=name, operand=operand):
            return (name, meta_mod.Pointer(operand))
        case inst_mod.ICmp(name=name, cond=cond, operand0=o0, operand1=o1):
            return (name, meta_mod.Predicate(cond, o0, o1))
        case _:
            return None


def make_alias(func):
    def fold_fn(bb_name, _, alias):
        bb = bbpool.find(bb_name, bbpool.pool)
        for stmt in bb.stmts:
            r = calc_alias(stmt)
            if r is not None:
                key, v = r
                alias = meta_mod.Alias.add(key, v, alias)
        return alias

    alias = cfg_mod.fold(fold_fn, func.cfg, meta_mod.Alias.empty())
    return meta_mod.Meta(alias)
