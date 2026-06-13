from deffai.ir.type_ import Integer
from deffai.ir.cond import Cond
from deffai.ir.expr import ConstInt, Name, TypedVar
from deffai.ir import metadata as M


def _v(n):
    return Name(TypedVar(Integer(32), n))


def test_alias_add_is_immutable():
    a = M.Alias.empty()
    a2 = M.Alias.add("%x", M.Pointer(_v("%p")), a)
    assert a == {}                       # original unchanged
    assert M.Alias.find("%x", a2).__class__ is M.Pointer
    assert M.Alias.find_opt("%y", a2) is None


def test_alias_pp_sorted():
    a = M.Alias.empty()
    a = M.Alias.add("%b", M.Pointer(_v("%p")), a)
    a = M.Alias.add("%a", M.Predicate(Cond.Eq, _v("%x"), ConstInt(Integer(32), 0)), a)
    # sorted by key: %a then %b
    assert M.Alias.pp(a) == "alias : %a<->(eq i32 %x i32 0) %b<->*(i32 %p) "


def test_metadata_pp():
    assert M.pp(M.Empty) == "empty metadata"
    a = M.Alias.add("%x", M.Pointer(_v("%p")), M.Alias.empty())
    assert M.pp(M.Meta(a)) == "alias : %x<->*(i32 %p) "
