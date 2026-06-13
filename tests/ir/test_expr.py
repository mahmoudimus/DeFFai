import pytest

from deffai.ir.type_ import Integer, Float
from deffai.ir.expr import (
    ConstInt, ConstFP, Name, Vector, Void, Undef, TypedVar,
    typed_var_of_expr, get_type, pp,
)


def test_typed_var_of_expr():
    e = Name(TypedVar(Integer(64), "%x"))
    assert typed_var_of_expr(e).name == "%x"
    with pytest.raises(ValueError):
        typed_var_of_expr(ConstInt(Integer(32), 1))


def test_get_type():
    assert get_type(ConstInt(Integer(32), 7)) == Integer(32)
    assert get_type(Name(TypedVar(Integer(8), "%y"))) == Integer(8)
    with pytest.raises(ValueError):
        get_type(Undef)


def test_pp():
    assert pp(ConstInt(Integer(32), 7)) == "i32 7"
    assert pp(Name(TypedVar(Integer(64), "%x"))) == "i64 %x"
    assert pp(Void(Float)) == "void"
    assert pp(Undef) == "undef"
    v = Vector(Integer(8), (ConstInt(Integer(8), 1), ConstInt(Integer(8), 2)))
    assert pp(v) == "i8 <i8 1,i8 2,>"


def test_constint_uses_python_bigint():
    big = 2 ** 100
    assert get_type(ConstInt(Integer(128), big)) == Integer(128)
    assert pp(ConstInt(Integer(128), big)) == f"i128 {big}"


def test_hashable():
    assert ConstInt(Integer(32), 1) == ConstInt(Integer(32), 1)
    assert len({ConstInt(Integer(32), 1), ConstInt(Integer(32), 1)}) == 1
