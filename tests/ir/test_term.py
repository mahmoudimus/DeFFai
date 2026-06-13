from deffai.ir.type_ import Integer, Label
from deffai.ir.expr import ConstInt, Name, TypedVar
from deffai.ir import term as T


def _lbl(n):
    return Name(TypedVar(Label, n))


def test_br_pp():
    assert T.pp(T.Br("bb0", _lbl("bb1"))) == "br label bb1"


def test_condbr_pp():
    t = T.CondBr("bb0", Name(TypedVar(Integer(1), "%c")), _lbl("bbT"), _lbl("bbF"))
    assert T.pp(t) == "condbr i1 %c label bbT label bbF"


def test_ret_exit_other_pp():
    assert T.pp(T.Ret("bb0", ConstInt(Integer(32), 0))) == "ret i32 0"
    assert T.pp(T.Exit("bb0")) == "exit"
    assert T.pp(T.Other) == "other"


def test_switch_pp():
    succ = (
        (ConstInt(Integer(32), 1), _lbl("bbA")),
        (ConstInt(Integer(32), 2), _lbl("bbB")),
    )
    t = T.Switch("bb0", Name(TypedVar(Integer(32), "%s")), _lbl("bbDef"), succ)
    # pp_switch_succ: "\\l" + ",\\l ".join("e1 e2")
    assert T.pp(t) == "switch i32 %s label bbDef [\\li32 1 label bbA,\\l i32 2 label bbB]"


def test_callsite_pp_args_concatenated():
    t = T.CallSite("bb0", "foo", (ConstInt(Integer(32), 1), ConstInt(Integer(32), 2)))
    assert T.pp(t) == "call foo(i32 1i32 2)"


def test_hashable():
    a = T.Br("bb0", _lbl("bb1"))
    b = T.Br("bb0", _lbl("bb1"))
    assert a == b and len({a, b}) == 1
