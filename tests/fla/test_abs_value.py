from deffai.ir.op import Op
from deffai.ir.cond import Cond
from deffai.fla import abs_value as V
from deffai.fla.abs_value import (
    Int, IntSet, IntTop, IntBot,
    Addr, AddrSet,
    AbsInt, AbsAddr, AbsTop, AbsBot,
    IntLiteral, AddrLiteral,
)


# --- integer lattice -------------------------------------------------------- #
def test_int_join_meet():
    assert Int.join(IntSet({1, 2}), IntSet({2, 3})) == IntSet({1, 2, 3})
    assert Int.meet(IntSet({1, 2}), IntSet({2, 3})) == IntSet({2})
    assert Int.meet(IntSet({1}), IntSet({2})) == IntBot     # empty inter -> Bot
    assert Int.join(IntTop, IntSet({1})) == IntTop


def test_int_binop_cartesian():
    assert Int.BinOp.add(IntSet({1, 2}), IntSet({10})) == IntSet({11, 12})
    assert Int.BinOp.sub(IntSet({5}), IntSet({3})) == IntSet({2})
    assert Int.BinOp.mul(IntSet({2, 3}), IntSet({4})) == IntSet({8, 12})
    assert Int.BinOp.logor(IntSet({1}), IntSet({2})) == IntSet({3})
    assert Int.BinOp.shr(IntSet({8}), IntSet({1})) == IntSet({4})
    assert Int.BinOp.add(IntTop, IntSet({1})) == IntTop
    assert Int.BinOp.add(IntBot, IntSet({1})) == IntBot


def test_truncated_div_rem_matches_zarith():
    # zarith Z.div / Z.rem truncate toward zero (unlike Python //, %)
    assert Int.BinOp.div(IntSet({-7}), IntSet({2})) == IntSet({-3})
    assert Int.BinOp.rem(IntSet({-7}), IntSet({2})) == IntSet({-1})
    assert Int.BinOp.div(IntSet({7}), IntSet({-2})) == IntSet({-3})


def test_int_compop():
    one, zero = IntSet({1}), IntSet({0})
    assert Int.CompOp.eq(IntSet({3}), IntSet({3})) == one
    assert Int.CompOp.eq(IntSet({3}), IntSet({4})) == zero
    assert Int.CompOp.ne(IntSet({3}), IntSet({4})) == one
    assert Int.CompOp.lt(IntSet({1, 2}), IntSet({3, 4})) == one    # max<min
    assert Int.CompOp.lt(IntSet({1, 5}), IntSet({3})) == zero
    # Top/Bot guards
    assert Int.CompOp.lt(IntBot, IntSet({1})) == IntTop
    assert Int.CompOp.lt(IntTop, IntSet({1})) == IntBot


def test_int_widen():
    assert Int.widen(IntSet({1}), IntSet({1})) == IntSet({1})       # equal -> n2
    assert Int.widen(IntSet({1}), IntSet({1, 2})) == IntBot         # grew -> Bot
    assert Int.widen(IntSet({1, 2}), IntSet({1})) == IntSet({1, 2})  # not <= -> n1


# --- product domain --------------------------------------------------------- #
def test_product_le_join():
    assert V.le(AbsBot, AbsInt(IntSet({1})))
    assert V.le(AbsInt(IntSet({1})), AbsTop)
    assert not V.le(AbsTop, AbsBot)
    assert V.join(AbsInt(IntSet({1})), AbsInt(IntSet({2}))) == AbsInt(IntSet({1, 2}))
    assert V.join(AbsBot, AbsInt(IntSet({1}))) == AbsInt(IntSet({1}))


def test_product_binop_and_unhandled_ops():
    a, b = AbsInt(IntSet({1})), AbsInt(IntSet({2}))
    assert V.binop(Op.Add, a, b) == AbsInt(IntSet({3}))
    assert V.binop(Op.Mul, a, b) == AbsInt(IntSet({2}))
    # And/Xor/Shl/LShr are unhandled -> AbsBot (faithful to the OCaml `_ -> AbsBot`)
    assert V.binop(Op.And, a, b) == AbsBot
    assert V.binop(Op.Xor, a, b) == AbsBot
    assert V.binop(Op.Add, AbsBot, b) == AbsBot
    assert V.binop(Op.Add, AbsTop, b) == AbsTop


def test_product_compop_orderings():
    # Sgt -> CompOp.lt(v1,v2); Slt -> CompOp.lt(v2,v1)   (faithful to absValue.ml)
    lo, hi = AbsInt(IntSet({1})), AbsInt(IntSet({5}))
    assert V.compop(Cond.Sgt, lo, hi) == AbsInt(IntSet({1}))   # max(1)<min(5) -> 1
    assert V.compop(Cond.Slt, lo, hi) == AbsInt(IntSet({0}))   # max(5)<min(1)? no -> 0
    assert V.compop(Cond.Eq, lo, lo) == AbsInt(IntSet({1}))
    # unhandled predicates (Ugt/Ult/...) -> AbsBot
    assert V.compop(Cond.Ugt, lo, hi) == AbsBot
    # non-int operands for Eq -> {0,1}
    assert V.compop(Cond.Eq, AbsTop, lo) == AbsInt(IntSet({0, 1}))


def test_alpha_and_pp():
    assert V.alpha(IntLiteral(7)) == AbsInt(IntSet({7}))
    assert V.alpha(AddrLiteral("p")) == AbsAddr(AddrSet({"p"}))
    assert V.pp(AbsInt(IntSet({2, 1}))) == "IntSet : {1, 2}"
    assert V.pp(AbsAddr(AddrSet({"a"}))) == "{a }"      # nested copy: trailing space
    assert V.pp(AbsTop) == "AbsTop"
