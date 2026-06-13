"""Insert Prune/NPrune constraint nodes after conditional/switch branches.
Port of src/transform/transform3.ml. Mutates the global bbpool and returns a
Module with updated cfgs. Prune blocks have `loc = ""` so CCM excludes them from
the recovered (real-LLVM) sub-CFGs.
"""
from __future__ import annotations

from dataclasses import replace

from deffai.ir import bbpool
from deffai.ir import expr as expr_mod
from deffai.ir import term as term_mod
from deffai.ir.basicblock import Basicblock
from deffai.ir.expr import ConstInt, Name, TypedVar
from deffai.ir.inst import Prune, NPrune
from deffai.ir.stmt import Stmt
from deffai.ir.type_ import Label
from deffai.ir import module_ as Module


def _add_prune_node_func(f):
    cfg = dict(f.cfg)
    for bb_name in list(f.cfg.keys()):
        bb = bbpool.find_bb(bb_name)
        match bb.term:
            case term_mod.CondBr(cond=cond, succ0=succ0, succ1=succ1):
                match (cond, succ0, succ1):
                    case (Name(var=cv), Name(var=v0), Name(var=v1)):
                        cond_name, name0, name1 = cv.name, v0.name, v1.name
                    case _:
                        raise ValueError("unreachable")
                true_bb = bbpool.find(name0, bbpool.pool)
                false_bb = bbpool.find(name1, bbpool.pool)
                ty = expr_mod.get_type(cond)
                true_value = ConstInt(ty, 1)
                false_value = ConstInt(ty, 0)
                tname = bb.bb_name + "#prune_true"
                fname = bb.bb_name + "#prune_false"
                true_stmt = Stmt(tname, 0, Prune(cond_name, true_value), None)
                false_stmt = Stmt(fname, 0, Prune(cond_name, false_value), None)
                true_prune = Basicblock(bb.func_name, tname, (true_stmt,),
                                        term_mod.Br(tname, succ0), "")
                false_prune = Basicblock(bb.func_name, fname, (false_stmt,),
                                         term_mod.Br(fname, succ1), "")
                current = replace(bb, term=term_mod.CondBr(
                    bb_name=bb_name, cond=cond,
                    succ0=Name(TypedVar(Label, tname)),
                    succ1=Name(TypedVar(Label, fname))))
                bbpool.pool = bbpool.add(bb_name, current, bbpool.pool)
                bbpool.pool = bbpool.add(tname, true_prune, bbpool.pool)
                bbpool.pool = bbpool.add(fname, false_prune, bbpool.pool)
                cfg[bb_name] = [tname, fname]
                cfg[tname] = [true_bb.bb_name]
                cfg[fname] = [false_bb.bb_name]

            case term_mod.Switch(cond=cond, succ=succ, default_succ=default_succ):
                match cond:
                    case Name(var=cv):
                        cond_name = cv.name
                    case _:
                        raise ValueError("not a label")
                v_list = [v for (v, _d) in succ]
                bb_list = [d for (_v, d) in succ]
                stmt_list = []
                for v in v_list:
                    sname = bb_name + "#prune_" + expr_mod.pp(v)
                    stmt_list.append(Stmt(sname, 0, Prune(cond_name, v), None))
                default_name = bb_name + "#prune_default"
                default_stmt = Stmt(default_name, 0,
                                    NPrune(cond_name, tuple(v_list)), None)
                prune_bbs = []
                for dest_expr, stmt in zip(bb_list, stmt_list):
                    pb = Basicblock(bb.func_name, stmt.bb_name, (stmt,),
                                    term_mod.Br(stmt.bb_name, dest_expr), "")
                    bbpool.pool = bbpool.add(stmt.bb_name, pb, bbpool.pool)
                    prune_bbs.append(pb)
                default_bb = Basicblock(bb.func_name, default_name, (default_stmt,),
                                        term_mod.Br(default_name, default_succ), "")
                bbpool.pool = bbpool.add(default_name, default_bb, bbpool.pool)
                current = replace(bb, term=term_mod.Switch(
                    bb_name=bb_name, cond=cond,
                    default_succ=Name(TypedVar(Label, default_bb.bb_name)),
                    succ=tuple((v, Name(TypedVar(Label, pb.bb_name)))
                               for v, pb in zip(v_list, prune_bbs))))
                bbpool.pool = bbpool.add(bb_name, current, bbpool.pool)
                cfg[bb_name] = [default_bb.bb_name] + [pb.bb_name for pb in prune_bbs]
                for prune_bb, next_dest in zip([default_bb] + prune_bbs,
                                               [default_succ] + bb_list):
                    match next_dest:
                        case Name(var=nv):
                            cfg[prune_bb.bb_name] = [nv.name]
                        case _:
                            raise ValueError("not a label")
            case _:
                pass
    return replace(f, cfg=cfg)


def add_prune_node(m):
    function_map = dict(m.function_map)
    for s in list(m.function_map.keys()):
        function_map[s] = _add_prune_node_func(m.function_map[s])
    return replace(m, function_map=function_map)
