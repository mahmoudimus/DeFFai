from deffai.fla import ctg, flactxt
from deffai.fla.flactxt import FlaCtxt, Cond
from deffai.analyzer import states as States
from deffai.fla.abs_memory import AbstractMemory as Mem
from deffai.fla.abs_value import AbsInt, IntSet
from deffai.ir import bbpool
from deffai.ir.basicblock import Basicblock
from deffai.ir.function_ import Function
from deffai.ir.term import Ret
from deffai.ir.expr import ConstInt
from deffai.ir.type_ import Integer


def setup_function(_):
    bbpool.reset()
    flactxt.reset()
    ctg.reset()


def test_get_ctxts_and_make_ctg_transition():
    flactxt.set_size(2)
    A = Basicblock("f", "A", (), Ret("A", ConstInt(Integer(32), 0)), "A")
    bbpool.pool = bbpool.add("A", A, bbpool.pool)

    c1 = FlaCtxt(((("sw", Cond("1")),),))   # one frame
    empty = flactxt.empty()
    nonbot = Mem.update("x", AbsInt(IntSet({1})), Mem.empty())
    summary = States.empty()
    summary = States.update((A, c1), nonbot, summary)
    summary = States.update((A, empty), nonbot, summary)

    f = Function("f", {"A": []}, (), entry="A")
    ctg.get_ctxts(f, summary)
    assert ctg.contexts == {c1, empty}

    ctg.make_ctg()
    # empty -> c1 (c1 is empty with one frame pushed); c1 has no successor among contexts
    assert ctg.find(empty) == {c1}
    assert ctg.find_opt(c1) is None


def test_pred():
    flactxt.set_size(2)
    empty = flactxt.empty()
    c1 = FlaCtxt(((("sw", Cond("1")),),))
    ctg.ctg = {empty: {c1}}
    assert ctg.pred(c1, ctg.ctg) == [empty]
    assert ctg.pred(empty, ctg.ctg) == []
