import pytest

from deffai.ir import bbpool, module_ as M
from deffai.ir.function_ import Function
from deffai.ir.basicblock import Basicblock
from deffai.ir.term import Br, Ret
from deffai.ir.expr import ConstInt, Name, TypedVar
from deffai.ir.type_ import Integer, Label


def _func(name, cfg, entry):
    return Function(name, cfg, (), entry=entry)


def test_find_prefix_and_missing():
    m = M.empty()
    m = M.add("foo", _func("foo_impl", {}, ""), m)
    m = M.add("bar", _func("bar_impl", {}, ""), m)
    assert M.find("foo", m).function_name == "foo_impl"
    with pytest.raises(ValueError):
        M.find("zzz", m)


def test_main_lookup():
    m = M.empty()
    m = M.add("main", _func("main", {}, ""), m)
    assert M.main(m).function_name == "main"


def test_next_uses_pool_and_cfg():
    bbpool.reset()
    a = Basicblock("f", "A", (), Br("A", Name(TypedVar(Label, "B"))), "A")
    b = Basicblock("f", "B", (), Ret("B", ConstInt(Integer(32), 0)), "B")
    bbpool.pool = bbpool.add("A", a, bbpool.pool)
    bbpool.pool = bbpool.add("B", b, bbpool.pool)
    cfg = {"A": ["B"], "B": []}
    m = M.add("f", _func("f", cfg, "A"), M.empty())
    succs = M.next("A", m)
    assert [bb.bb_name for bb in succs] == ["B"]
    bbpool.reset()
