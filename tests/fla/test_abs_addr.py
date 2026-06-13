from deffai.fla import abs_addr as A
from deffai.fla.abs_addr import AddrSet, AddrTop, AddrBot


def test_lattice():
    assert A.le(AddrBot, AddrTop)
    assert A.le(AddrSet({"a"}), AddrSet({"a", "b"}))
    assert not A.le(AddrSet({"a", "b"}), AddrSet({"a"}))
    assert A.join(AddrSet({"a"}), AddrSet({"b"})) == AddrSet({"a", "b"})
    assert A.meet(AddrSet({"a", "b"}), AddrSet({"b", "c"})) == AddrSet({"b"})
    assert A.join(AddrTop, AddrSet({"a"})) == AddrTop


def test_alpha_min_pp():
    assert A.alpha("x") == AddrSet({"x"})
    assert A.min_elt(AddrSet({"y", "a", "m"})) == "a"
    assert A.pp(AddrSet({"b", "a"})) == "{a}{b}"   # standalone: no trailing space
    assert A.pp(AddrTop) == "AddrTop"
