from deffai.ir.type_ import Integer
from deffai.ir.op import Op
from deffai.ir.cond import Cond
from deffai.ir.expr import ConstInt, Name, TypedVar
from deffai.ir import inst as I


def _v(n):
    return Name(TypedVar(Integer(32), n))


def test_binaryop_pp():
    i = I.BinaryOp("%c", Op.Add, _v("%a"), ConstInt(Integer(32), 1), Integer(32))
    assert I.pp(i) == "%c = + i32 %a i32 1"


def test_icmp_pp():
    i = I.ICmp("%t", Cond.Eq, _v("%a"), ConstInt(Integer(32), 5), Integer(1))
    assert I.pp(i) == "%t = icmp eq i32 %a i32 5"


def test_load_store_pp():
    assert I.pp(I.Load("%x", _v("%p"), Integer(32))) == "%x = load i32 %p"
    assert I.pp(I.Store(_v("%v"), "%p", Integer(32))) == "store i32 %v i32 %p"


def test_gep_pp_with_indices():
    i = I.GetElementPtr("%g", Integer(32), _v("%base"),
                        (ConstInt(Integer(32), 0), ConstInt(Integer(32), 4)))
    assert I.pp(i) == "%g = getelementptr i32 i32 %base, i32 0, i32 4"


def test_casts_pp():
    assert I.pp(I.Zext("%z", _v("%a"), Integer(64))) == "%z = zext i32 %a to i64"
    assert I.pp(I.Trunc("%t", _v("%a"), Integer(8))) == "%t = trunc i32 %a to i8"


def test_prune_nprune_pp():
    assert I.pp(I.Prune("c", ConstInt(Integer(32), 3))) == "prune c i32 3"
    np = I.NPrune("c", (ConstInt(Integer(32), 1), ConstInt(Integer(32), 2)))
    assert I.pp(np) == "!prune c i32 1, i32 2"


def test_other_and_call_pp():
    assert I.pp(I.Other) == "Other"
    assert I.pp(I.Call("%r", "foo", (), Integer(32))) == "call %r"


def test_hashable():
    a = I.BinaryOp("%c", Op.Add, _v("%a"), _v("%b"), Integer(32))
    b = I.BinaryOp("%c", Op.Add, _v("%a"), _v("%b"), Integer(32))
    assert a == b and len({a, b}) == 1
