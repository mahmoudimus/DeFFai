import pytest

from deffai.ir.type_ import (
    Integer, Pointer, Vector, Array, Float, Void, Undef,
    get_bitwidth, get_size, pp,
)


def test_bitwidth_integer_floor_8():
    assert get_bitwidth(Integer(32)) == 32
    assert get_bitwidth(Integer(1)) == 8   # bitwidth < 8 -> 8


def test_bitwidth_pointer_and_aggregates():
    assert get_bitwidth(Pointer(Integer(64))) == 8
    assert get_bitwidth(Vector(4, Integer(8))) == 8       # vector -> element width
    assert get_bitwidth(Array(4, Integer(8))) == 32       # array -> width * size


def test_bitwidth_unsupported_raises():
    with pytest.raises(ValueError):
        get_bitwidth(Float)


def test_get_size():
    assert get_size(Vector(4, Integer(8))) == 4
    assert get_size(Array(7, Integer(16))) == 7
    with pytest.raises(ValueError):
        get_size(Integer(32))


def test_pp():
    assert pp(Integer(32)) == "i32"
    assert pp(Pointer(Integer(8))) == "i8*"
    assert pp(Vector(4, Integer(32))) == "<4 x i32>"
    assert pp(Array(2, Pointer(Integer(8)))) == "[2 x i8*]"
    assert pp(Void) == "void"
    assert pp(Undef) == "undef"


def test_structural_equality_and_hash():
    assert Integer(32) == Integer(32)
    assert Integer(32) != Integer(64)
    assert Float == Float
    assert len({Integer(32), Integer(32), Vector(4, Integer(8))}) == 2
