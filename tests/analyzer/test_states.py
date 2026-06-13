import pytest

from deffai.analyzer import states as States
from deffai.analyzer.states import No_state
from deffai.fla import flactxt
from deffai.fla.flactxt import FlaCtxt, Cond
from deffai.fla.abs_memory import AbstractMemory as Mem
from deffai.fla.abs_value import AbsInt, IntSet
from deffai.ir.basicblock import Basicblock
from deffai.ir.term import Ret
from deffai.ir.expr import ConstInt
from deffai.ir.type_ import Integer


def _bb(name):
    return Basicblock("f", name, (), Ret(name, ConstInt(Integer(32), 0)), name)


def test_update_find_mem_membership():
    bb = _bb("A")
    c = flactxt.empty()
    s = States.update((bb, c), Mem.empty(), States.empty())
    assert States.find_mem((bb, c), s) == Mem.empty()
    assert States.mem((bb, c), s)
    assert States.mem_(bb, s)
    assert States.find_mem_option((bb, FlaCtxt(((("x", Cond("1")),),))), s) is None


def test_update_joins_existing():
    bb = _bb("A")
    c = flactxt.empty()
    s = States.empty()
    s = States.update((bb, c), Mem.update("x", AbsInt(IntSet({1})), Mem.empty()), s)
    s = States.update((bb, c), Mem.update("x", AbsInt(IntSet({2})), Mem.empty()), s)
    assert Mem.find("x", States.find_mem((bb, c), s)) == AbsInt(IntSet({1, 2}))


def test_find_mem_missing_raises_no_state():
    s = States.empty()
    with pytest.raises(No_state):
        States.find_mem((_bb("Z"), flactxt.empty()), s)
