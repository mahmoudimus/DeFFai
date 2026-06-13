import pytest

from deffai.ir import bbpool
from deffai.ir.basicblock import Basicblock
from deffai.ir.term import Ret
from deffai.ir.expr import ConstInt
from deffai.ir.type_ import Integer


def _bb(name):
    return Basicblock("f", name, (), Ret(name, ConstInt(Integer(32), 0)), name)


def test_add_persistent_and_snapshot_survives():
    m = bbpool.empty()
    m = bbpool.add("A", _bb("A"), m)
    snapshot = m                       # capture before further adds
    m = bbpool.add("B", _bb("B"), m)
    assert "B" not in snapshot         # snapshot unaffected by later add
    assert bbpool.mem("B", m)


def test_global_pool_find_and_reset():
    bbpool.reset()
    bbpool.pool = bbpool.add("entry", _bb("entry"), bbpool.pool)
    assert bbpool.find_bb("entry").bb_name == "entry"
    bbpool.reset()
    with pytest.raises(KeyError):
        bbpool.find_bb("entry")
