import pytest

from deffai.fla import flactxt
from deffai.fla.flactxt import FlaCtxt, Cond, Empty
from deffai.ir.basicblock import Basicblock
from deffai.ir.term import Switch, Ret
from deffai.ir.expr import ConstInt, Name, TypedVar
from deffai.ir.type_ import Integer, Label


def setup_function(_):
    flactxt.reset()


def test_hashable_structural_equality():
    a = FlaCtxt((( ("bb1", Cond("3")), ),))
    b = FlaCtxt((( ("bb1", Cond("3")), ),))
    assert a == b and hash(a) == hash(b)
    assert len({a, b}) == 1                  # usable as set/dict key
    assert a != FlaCtxt((( ("bb1", Cond("4")), ),))


def test_push_back_bounded_by_size():
    flactxt.set_size(2)
    c = flactxt.empty()
    for i in range(3):
        c = flactxt.push_back({f"bb{i}": Cond(str(i))}, c)
    assert len(c.frames) == 2                 # oldest dropped
    # most-recent first: bb2 then bb1
    assert c.frames[0] == (("bb2", Cond("2")),)
    assert c.frames[1] == (("bb1", Cond("1")),)


def test_push_back_size_zero_is_empty():
    flactxt.set_size(0)
    c = flactxt.push_back({"bb": Cond("1")}, flactxt.empty())
    assert c == FlaCtxt(())


def test_get_tf_value_default():
    flactxt.set_size(2)
    tf_ctxt = flactxt.push_back({"bb": Cond("t")}, flactxt.empty())
    assert flactxt.get_tf(tf_ctxt) is True
    f_ctxt = flactxt.push_back({"bb": Cond("f")}, flactxt.empty())
    assert flactxt.get_tf(f_ctxt) is False
    v_ctxt = flactxt.push_back({"bb": Cond("42")}, flactxt.empty())
    assert flactxt.get_value(v_ctxt) == 42
    d_ctxt = flactxt.push_back({"bb": Cond("default")}, flactxt.empty())
    assert flactxt.is_default(d_ctxt) is True
    assert flactxt.is_default(v_ctxt) is False


def test_apply_switch_derives_contexts():
    flactxt.set_size(2)
    state = Name(TypedVar(Integer(32), "%s"))
    succ = (
        (ConstInt(Integer(32), 1), Name(TypedVar(Label, "bbA"))),
        (ConstInt(Integer(32), 2), Name(TypedVar(Label, "bbB"))),
    )
    sw = Basicblock("f", "sw", (), Switch("sw", state, Name(TypedVar(Label, "bbDef")), succ), "sw")

    def blk(name):
        return Basicblock("f", name, (), Ret(name, ConstInt(Integer(32), 0)), name)

    nexts = [blk("bbA"), blk("bbB"), blk("bbDef")]
    out = flactxt.apply(sw, nexts, flactxt.empty(), None)
    got = {nb.bb_name: ctxt.frames[0] for nb, ctxt in out}
    assert got["bbA"] == (("sw", Cond("1")),)
    assert got["bbB"] == (("sw", Cond("2")),)
    assert got["bbDef"] == (("sw", Cond("default")),)


def test_apply_non_switch_passes_context_through():
    flactxt.set_size(2)
    bb = Basicblock("f", "b", (), Ret("b", ConstInt(Integer(32), 0)), "b")
    c = flactxt.push_back({"x": Cond("1")}, flactxt.empty())
    nb = Basicblock("f", "n", (), Ret("n", ConstInt(Integer(32), 0)), "n")
    out = flactxt.apply(bb, [nb], c, None)
    assert out == [(nb, c)]


def test_pp_assigns_labels():
    flactxt.set_size(2)
    c = flactxt.push_back({"blockX": Cond("5")}, flactxt.empty())
    # first unseen bb-name gets label "1"
    assert flactxt.pp(c) == "(1:5)"
    # same name reuses the label
    assert flactxt.pp(c) == "(1:5)"
