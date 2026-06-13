from deffai.fla import ccm, flactxt
from deffai.analyzer import states as States
from deffai.fla.abs_memory import AbstractMemory as Mem
from deffai.fla.abs_value import AbsInt, IntSet
from deffai.ir import bbpool
from deffai.ir.basicblock import Basicblock
from deffai.ir.function_ import Function
from deffai.ir.term import Br, Ret
from deffai.ir.expr import ConstInt, Name, TypedVar
from deffai.ir.type_ import Integer, Label


def setup_function(_):
    bbpool.reset()
    flactxt.reset()
    ccm.reset()


def test_make_builds_subcfg():
    flactxt.set_size(2)
    A = Basicblock("f", "A", (), Br("A", Name(TypedVar(Label, "B"))), "A")
    B = Basicblock("f", "B", (), Ret("B", ConstInt(Integer(32), 0)), "B")
    bbpool.pool = bbpool.add("A", A, bbpool.pool)
    bbpool.pool = bbpool.add("B", B, bbpool.pool)

    empty = flactxt.empty()
    nonbot = Mem.update("x", AbsInt(IntSet({1})), Mem.empty())
    summary = States.empty()
    summary = States.update((A, empty), nonbot, summary)
    summary = States.update((B, empty), nonbot, summary)

    f = Function("f", {"A": ["B"], "B": []}, (), entry="A")
    ccm.make(f, f, summary, bbpool.pool)

    sub = ccm.find_(empty)
    assert sub == {"A": ["B"], "B": []}


def test_get_ctxts_collects_nonbot_plus_empty():
    flactxt.set_size(2)
    A = Basicblock("f", "A", (), Ret("A", ConstInt(Integer(32), 0)), "A")
    bbpool.pool = bbpool.add("A", A, bbpool.pool)
    empty = flactxt.empty()
    summary = States.update((A, empty), Mem.update("x", AbsInt(IntSet({1})), Mem.empty()),
                            States.empty())
    f = Function("f", {"A": []}, (), entry="A")
    assert ccm.get_ctxts(f, summary) == {empty}
