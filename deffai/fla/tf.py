"""FLA transfer function. Port of transformer/tF.ml (and abstractSemantics.ml).

Drives the abstract interpretation: `transfer(bb, mem)` runs each statement then
the terminator. `prune`/`nprune` narrow memory using the function's metadata
predicates after a (true/false) branch. `Z.t` -> `int`. Memory-is-bot tests use
`mem is MemBot` (the OCaml `mem = AbsMemory.bot`, which — unlike `is_bot` — does
NOT treat an empty `Mem` as bot).
"""
from __future__ import annotations

from deffai.analyzer import env
from deffai.analyzer import init
from deffai.fla import abs_value as V
from deffai.fla.abs_memory import AbstractMemory as Mem, MemBot
from deffai.ir import expr as expr_mod
from deffai.ir import metadata as meta_mod
from deffai.ir import module_ as Module
from deffai.ir import bbpool
from deffai.ir.cond import Cond
from deffai.ir import inst as inst_mod
from deffai.ir import term as term_mod
from deffai.ir.expr import ConstInt, Name, Void


def _is_bot(mem) -> bool:
    return mem is MemBot


def set_constraint(value, v):
    match value:
        case V.AbsInt(v=v_):
            return V.AbsInt(v_)
        case _:
            return value


def set_constraint_cond(cond: Cond, value, v):
    match cond:
        case Cond.Eq:
            return V.app_eq(value, v)
        case Cond.Ne:
            return V.app_ne(value, v)
        case Cond.Slt:
            return V.app_slt(value, v)
        case Cond.Sge:
            return V.app_sge(value, v)
        case _:
            raise ValueError("set_constraint_cond : not imple")


def abs_eval(e, mem):
    match e:
        case ConstInt(value=value):
            return V.alpha(V.IntLiteral(value), "")
        case Name(var=var):
            try:
                a = env.find(var.name, env.env)
                return Mem.find(a, mem)
            except Exception:
                return V.bot
        case Void():
            return V.bot
        case _:
            return V.bot


def nprune(s: str, v, mem, meta):
    a = env.find(s, env.env)
    v_ = Mem.find(a, mem)
    pruned_v = V.sub(v_, v)
    if V.le(pruned_v, V.bot):
        return MemBot
    if mem is MemBot:
        return mem
    match meta:
        case meta_mod.Meta(alias=alias):
            found = meta_mod.Alias.find_opt(s, alias)
            match found:
                case meta_mod.Predicate():
                    return mem
                case meta_mod.Pointer(expr=e):
                    match e:
                        case Name(var=var):
                            s2 = var.name
                        case _:
                            raise ValueError("error1")
                    a = env.find(s2, env.env)
                    a_ = Mem.find(a, mem)
                    match a_:
                        case V.AbsAddr(v=av):
                            def step(addr, mem):
                                v_inner = Mem.find(addr, mem)
                                v2 = V.sub(v_inner, v)
                                if V.le(v2, V.bot):
                                    return MemBot
                                return Mem.update(addr, v2, mem)
                            return V.Addr.fold(step, av, mem)
                        case _:
                            return mem
                case _:
                    return mem
        case meta_mod._Empty():
            raise ValueError("Nothing to Prune")


def prune(s: str, v, mem, meta):
    a = env.find(s, env.env)
    v_ = Mem.find(a, mem)
    pruned_v = V.meet(v_, v)
    if V.le(pruned_v, V.bot):
        return MemBot
    if V.le(v, V.bot):
        return mem
    t = V.alpha(V.IntLiteral(1), "")
    f = V.alpha(V.IntLiteral(0), "")

    match meta:
        case meta_mod._Empty():
            raise ValueError("Nothing to Prune")
        case meta_mod.Meta(alias=alias):
            found = meta_mod.Alias.find_opt(s, alias)
        case _:
            raise ValueError("prune meta")

    if found is None:
        return mem

    match found:
        case meta_mod.Pointer(expr=e):
            a = env.find(s, env.env)
            v_ = Mem.find(a, mem)
            pruned_v = V.meet(v, v_)
            if V.le(pruned_v, V.bot):
                return MemBot
            mem = Mem.update(a, pruned_v, mem)
            match e:
                case Name(var=var):
                    s2 = var.name
                case _:
                    raise ValueError("error1")
            a = env.find(s2, env.env)
            a_ = Mem.find(a, mem)
            match a_:
                case V.AbsAddr(v=av):
                    def step(addr, mem):
                        v_inner = Mem.find(addr, mem)
                        v2 = V.meet(v, v_inner)
                        if V.le(v2, V.bot):
                            return MemBot
                        return Mem.update(addr, v2, mem)
                    return V.Addr.fold(step, av, mem)
                case _:
                    return mem

        case meta_mod.Predicate(cond=cond, operand0=op0, operand1=op1):
            # NE
            if cond == Cond.Ne and v == f:
                match (op0, op1):
                    case (Name(var=var), ConstInt()):
                        return prune(var.name, abs_eval(op1, mem), mem, meta)
                    case (ConstInt(), Name(var=var)):
                        return prune(var.name, abs_eval(op0, mem), mem, meta)
                    case _:
                        return mem
            if cond == Cond.Ne and v == t:
                match (op0, op1):
                    case (Name(var=var), ConstInt()):
                        a = env.find(var.name, env.env)
                        vv = Mem.find(a, mem)
                        pv = set_constraint_cond(Cond.Ne, vv, abs_eval(op1, mem))
                        if V.le(pv, V.bot):
                            return MemBot
                        mem = Mem.update(a, pv, mem)
                        return prune(var.name, pv, mem, meta)
                    case (ConstInt(), Name(var=var)):
                        a = env.find(var.name, env.env)
                        vv = Mem.find(a, mem)
                        return prune(var.name, set_constraint(vv, abs_eval(op0, mem)), mem, meta)
                    case _:
                        return mem
            # EQ
            if cond == Cond.Eq and v == t:
                match (op0, op1):
                    case (Name(var=var), ConstInt()):
                        a = env.find(var.name, env.env)
                        vv = Mem.find(a, mem)
                        pv = set_constraint_cond(cond, vv, abs_eval(op1, mem))
                        if V.le(pv, V.bot):
                            return MemBot
                        mem = Mem.update(a, pv, mem)
                        return prune(var.name, pv, mem, meta)
                    case (Name(), Name()):
                        return mem
                    case _:
                        raise ValueError("prune Eq not imp")
            if cond == Cond.Eq and v == f:
                match (op0, op1):
                    case (Name(var=var), ConstInt()):
                        a = env.find(var.name, env.env)
                        vv = Mem.find(a, mem)
                        pv = set_constraint_cond(Cond.Ne, vv, abs_eval(op1, mem))
                        if V.le(pv, V.bot):
                            return MemBot
                        mem = Mem.update(a, pv, mem)
                        return prune(var.name, pv, mem, meta)
                    case (Name(), Name()):
                        return mem
                    case _:
                        return mem
            # SLT
            if cond == Cond.Slt and v == t:
                match (op0, op1):
                    case (Name(var=var), ConstInt()):
                        a = env.find(var.name, env.env)
                        vv = Mem.find(a, mem)
                        pv = set_constraint_cond(cond, vv, abs_eval(op1, mem))
                        if V.le(pv, V.bot):
                            return MemBot
                        mem = Mem.update(a, pv, mem)
                        return prune(var.name, pv, mem, meta)
                    case (ConstInt(), Name()):
                        raise ValueError("slt")
                    case _:
                        return mem
            if cond == Cond.Slt and v == f:
                match (op0, op1):
                    case (Name(var=var), ConstInt()):
                        a = env.find(var.name, env.env)
                        vv = Mem.find(a, mem)
                        pv = set_constraint_cond(Cond.Sge, vv, abs_eval(op1, mem))
                        if V.le(pv, V.bot):
                            return MemBot
                        mem = Mem.update(a, pv, mem)
                        return prune(var.name, pv, mem, meta)
                    case (ConstInt(), Name()):
                        raise ValueError("slt")
                    case _:
                        return mem
            return mem


def _addr(stmt, suffix: int = 0) -> str:
    return f"{stmt.bb_name}{stmt.index}{suffix}"


def abs_interp_stmt(stmt, mem):
    instr = stmt.inst
    if mem is MemBot:
        return mem
    match instr:
        case inst_mod.ICmp(name=name, cond=cond, operand0=o0, operand1=o1):
            v1 = abs_eval(o0, mem)
            v2 = abs_eval(o1, mem)
            res = V.compop(cond, v1, v2, name)
            addr = _addr(stmt)
            env.env = env.add(name, addr, env.env)
            return Mem.update(addr, res, mem)
        case inst_mod.Select(name=name, operand0=o0, operand1=o1):
            v1 = abs_eval(o0, mem)
            v2 = abs_eval(o1, mem)
            res = V.join(v1, v2)
            addr = _addr(stmt)
            env.env = env.add(name, addr, env.env)
            return Mem.update(addr, res, mem)
        case inst_mod.BinaryOp(name=name, op=op, operand0=o0, operand1=o1):
            v1 = abs_eval(o0, mem)
            v2 = abs_eval(o1, mem)
            res = V.binop(op, v1, v2, name)
            addr = _addr(stmt)
            env.env = env.add(name, addr, env.env)
            return Mem.update(addr, res, mem)
        case inst_mod.Trunc(name=name, operand=operand) | \
                inst_mod.Sext(name=name, operand=operand) | \
                inst_mod.Zext(name=name, operand=operand):
            v = abs_eval(operand, mem)
            addr = _addr(stmt)
            env.env = env.add(name, addr, env.env)
            return Mem.update(addr, v, mem)
        case inst_mod.Alloc(name=name):
            addr = _addr(stmt, 0)
            a = _addr(stmt, 1)
            addr_v = V.alpha(V.AddrLiteral(a), name)
            mem2 = Mem.update(addr, addr_v, mem)
            env.env = env.add(name, addr, env.env)
            return mem2
        case inst_mod.Store(operand=operand, name=name):
            v = abs_eval(operand, mem)
            a = env.find(name, env.env)
            a_ = Mem.find(a, mem)
            match a_:
                case V.AbsAddr(v=av):
                    return V.Addr.fold(lambda addr, m: Mem.update(addr, v, m), av, mem)
                case _:
                    return mem
        case inst_mod.Load(name=name, operand=operand):
            addr = _addr(stmt)
            res = abs_eval(operand, mem)
            match res:
                case V.AbsAddr(v=av):
                    res2 = V.Addr.fold(
                        lambda a2, acc: V.join(acc, Mem.find(a2, mem)), av, V.bot
                    )
                case V.AbsTop():
                    res2 = V.top
                case V.AbsBot():
                    res2 = V.bot
                case V.AbsInt():
                    res2 = V.top
                case _:
                    res2 = V.top
            mem2 = Mem.update(addr, res2, mem)
            env.env = env.add(name, addr, env.env)
            return mem2
        case inst_mod.ReturnSite(name=name, ty=ty):
            res = abs_eval(Name(expr_mod.TypedVar(ty, "ret")), mem)
            addr = f"{stmt.bb_name}return"
            env.env = env.add(name, addr, env.env)
            return Mem.update(addr, res, mem)
        case inst_mod.Prune(cond=cond, value=value):
            v = abs_eval(value, mem)
            bb = bbpool.find(stmt.bb_name, bbpool.pool)
            func = Module.find(bb.func_name, init.llmodule())
            return prune(cond, v, mem, func.metadata)
        case inst_mod.NPrune(cond=cond, value=value):
            v = V.bot
            for ve in value:
                v = V.join(v, abs_eval(ve, mem))
            bb = bbpool.find(stmt.bb_name, bbpool.pool)
            func = Module.find(bb.func_name, init.llmodule())
            return nprune(cond, v, mem, func.metadata)
        case _:
            return mem


def abs_interp_term(term, mem):
    if mem is MemBot:
        return mem
    match term:
        case term_mod.Ret(ret=ret, bb_name=bb_name):
            res = abs_eval(ret, mem)
            addr = f"{bb_name}{-1}{0}"
            env.env = env.add("ret", addr, env.env)
            return Mem.update(addr, res, mem)
        case _:
            return mem


def abs_interp_global(v, mem):
    res = abs_eval(v.value, mem)
    addr = f"global{v.name}0"
    a = f"global{v.name}1"
    addr_v = V.alpha(V.AddrLiteral(a), v.name)
    mem2 = Mem.update(addr, addr_v, mem)
    mem2 = Mem.update(a, res, mem2)
    env.env = env.add(v.name, addr, env.env)
    return mem2


def transfer(bb, mem):
    for stmt in bb.stmts:
        mem = abs_interp_stmt(stmt, mem)
    return abs_interp_term(bb.term, mem)
