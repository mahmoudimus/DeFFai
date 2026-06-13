from deffai.ir.op import Op


def test_to_string():
    assert Op.Add.to_string() == "+"
    assert Op.SDiv.to_string() == "sdiv"
    assert Op.Shl.to_string() == "<<"
    assert Op.Xor.to_string() == "xor"


def test_pp_equals_to_string():
    for op in Op:
        assert op.pp() == op.to_string()
        assert str(op) == op.to_string()
