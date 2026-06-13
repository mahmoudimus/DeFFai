from deffai.fla.abs_memory import AbstractMemory as Mem, MemBot
from deffai.fla.abs_value import AbsInt, IntSet, AbsTop


def test_update_find():
    m = Mem.empty()
    m2 = Mem.update("%x", AbsInt(IntSet({5})), m)
    assert Mem.find("%x", m2) == AbsInt(IntSet({5}))
    assert Mem.find_opt("%x", m) is None       # original unchanged


def test_find_unknown_returns_top_and_membot_returns_bot():
    m = Mem.update("%x", AbsInt(IntSet({1})), Mem.empty())
    assert Mem.find("%y", m) == AbsTop          # unknown -> top
    assert Mem.find("", m) == AbsTop            # "" -> top
    assert Mem.find("%x", MemBot) == Mem._dom.bot


def test_is_bot():
    assert Mem.is_bot(MemBot)
    assert Mem.is_bot(Mem.empty())              # empty Mem treated as bot (OCaml quirk)
    assert not Mem.is_bot(Mem.update("%x", AbsTop, Mem.empty()))


def test_join():
    a = Mem.update("%x", AbsInt(IntSet({1})), Mem.empty())
    b = Mem.update("%x", AbsInt(IntSet({2})), Mem.empty())
    j = Mem.join(a, b)
    assert Mem.find("%x", j) == AbsInt(IntSet({1, 2}))
    assert Mem.join(MemBot, a) == a
    assert Mem.join(a, MemBot) == a


def test_le():
    small = Mem.update("%x", AbsInt(IntSet({1})), Mem.empty())
    big = Mem.update("%x", AbsInt(IntSet({1, 2})), Mem.empty())
    assert Mem.le(small, big)
    assert not Mem.le(big, small)
    assert Mem.le(MemBot, small)


def test_widen():
    a = Mem.update("%x", AbsInt(IntSet({1})), Mem.empty())
    b = Mem.update("%x", AbsInt(IntSet({1, 2})), Mem.empty())
    w = Mem.widen(a, b)
    # Int.widen({1},{1,2}) -> IntBot
    from deffai.fla.abs_value import IntBot
    assert Mem.find("%x", w) == AbsInt(IntBot)
    assert Mem.widen(MemBot, MemBot) is MemBot


def test_pp():
    m = Mem.update("%x", AbsInt(IntSet({7})), Mem.empty())
    assert Mem.pp(m) == "[ %x ↦ IntSet : {7}]\n"
    assert Mem.pp(MemBot) == "bot\n"
