from deffai.ir.cond import Cond


def test_to_string():
    assert Cond.Eq.to_string() == "eq"
    assert Cond.Ne.to_string() == "ne"
    assert Cond.Slt.to_string() == "slt"
    assert Cond.Uge.to_string() == "uge"


def test_pp_equals_to_string():
    for c in Cond:
        assert c.pp() == c.to_string()
        assert str(c) == c.to_string()
