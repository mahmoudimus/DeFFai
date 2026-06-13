from deffai.fla import tf
from deffai.analyzer import env
from deffai.fla.abs_memory import AbstractMemory as Mem
from deffai.fla.abs_value import AbsInt, IntSet, AbsTop
from deffai.ir.expr import ConstInt, Name, TypedVar
from deffai.ir.type_ import Integer
from deffai.ir.cond import Cond
from deffai.ir.op import Op
from deffai.ir import inst as I
from deffai.ir import metadata as M
from deffai.ir.stmt import Stmt
from deffai.ir.basicblock import Basicblock
from deffai.ir.term import Ret


def setup_function(_):
    env.reset()


def test_abs_eval_constint():
    assert tf.abs_eval(ConstInt(Integer(32), 9), Mem.empty()) == AbsInt(IntSet({9}))


def test_abs_eval_name_found_and_unknown():
    m = Mem.update("addr", AbsInt(IntSet({7})), Mem.empty())
    env.env = env.add("%x", "addr", env.env)
    assert tf.abs_eval(Name(TypedVar(Integer(32), "%x")), m) == AbsInt(IntSet({7}))
    # unknown name -> env.find returns "" -> Mem.find("") returns top
    assert tf.abs_eval(Name(TypedVar(Integer(32), "%z")), m) == AbsTop


def test_transfer_icmp_and_binop():
    s0 = Stmt("L", 0, I.BinaryOp("%c", Op.Add,
                                 ConstInt(Integer(32), 2), ConstInt(Integer(32), 3), Integer(32)))
    s1 = Stmt("L", 1, I.ICmp("%t", Cond.Eq, ConstInt(Integer(32), 5), ConstInt(Integer(32), 5), Integer(1)))
    bb = Basicblock("f", "L", (s0, s1), Ret("L", ConstInt(Integer(32), 0)), "L")
    out = tf.transfer(bb, Mem.empty())
    # %c = 2+3 = 5 ; %t = (5==5) = 1
    assert Mem.find(env.find("%c", env.env), out) == AbsInt(IntSet({5}))
    assert Mem.find(env.find("%t", env.env), out) == AbsInt(IntSet({1}))


def test_prune_eq_true_narrows_to_singleton():
    # %x lives at "ax" holding {3,4,5}; predicate c : (%x == 4)
    env.env = {"%x": "ax"}
    mem = Mem.update("ax", AbsInt(IntSet({3, 4, 5})), Mem.empty())
    alias = M.Alias.add("c", M.Predicate(Cond.Eq, Name(TypedVar(Integer(32), "%x")),
                                         ConstInt(Integer(32), 4)), M.Alias.empty())
    meta = M.Meta(alias)
    t = AbsInt(IntSet({1}))                      # branch taken (true)
    out = tf.prune("c", t, mem, meta)
    assert Mem.find("ax", out) == AbsInt(IntSet({4}))


def test_prune_eq_false_removes_value():
    env.env = {"%x": "ax"}
    mem = Mem.update("ax", AbsInt(IntSet({3, 4, 5})), Mem.empty())
    alias = M.Alias.add("c", M.Predicate(Cond.Eq, Name(TypedVar(Integer(32), "%x")),
                                         ConstInt(Integer(32), 4)), M.Alias.empty())
    meta = M.Meta(alias)
    f = AbsInt(IntSet({0}))                      # branch not taken (false)
    out = tf.prune("c", f, mem, meta)
    # Eq-false uses Ne constraint: remove 4 -> {3,5}
    assert Mem.find("ax", out) == AbsInt(IntSet({3, 5}))
