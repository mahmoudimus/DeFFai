"""Product abstract domain (integer-set x address-set). Port of
transformer/absValue.ml.

Structure (faithful to the OCaml nested modules):
  * integer lattice values: ``IntTop`` | ``IntSet(frozenset[int])`` | ``IntBot``
    with operations under the ``Int`` namespace (incl. ``Int.CompOp``,
    ``Int.BinOp``).
  * address lattice values: ``AddrTop`` | ``AddrSet(frozenset[str])`` | ``AddrBot``
    with operations under the ``Addr`` namespace.
  * product values: ``AbsTop`` | ``AbsInt(intval)`` | ``AbsAddr(addrval)`` | ``AbsBot``
    with the module-level functions (``le``/``join``/``meet``/``widen``/``binop``/
    ``compop``/``alpha``/...).

``Z.t`` -> Python ``int``. Division/remainder use *truncated* semantics to match
zarith's ``Z.div``/``Z.rem`` (Python ``//`` floors, which differs for negatives).
"""
from __future__ import annotations

from dataclasses import dataclass

from deffai.ir.cond import Cond
from deffai.ir.op import Op


# --------------------------------------------------------------------------- #
# truncated (toward-zero) division / remainder, matching zarith Z.div / Z.rem
# --------------------------------------------------------------------------- #
def _trunc_div(a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def _trunc_rem(a: int, b: int) -> int:
    return a - _trunc_div(a, b) * b


# --------------------------------------------------------------------------- #
# integer lattice
# --------------------------------------------------------------------------- #
class IntVal:
    __slots__ = ()


@dataclass(frozen=True)
class IntSet(IntVal):
    s: frozenset

    def __post_init__(self):
        object.__setattr__(self, "s", frozenset(self.s))


@dataclass(frozen=True)
class _IntTop(IntVal):
    pass


@dataclass(frozen=True)
class _IntBot(IntVal):
    pass


IntTop = _IntTop()
IntBot = _IntBot()


class Int:
    bot = IntBot
    top = IntTop

    @staticmethod
    def alpha(n: int) -> IntVal:
        return IntSet(frozenset({n}))

    @staticmethod
    def join(n1: IntVal, n2: IntVal) -> IntVal:
        match (n1, n2):
            case (_IntTop(), _) | (_, _IntTop()):
                return IntTop
            case (_IntBot(), _):
                return n2
            case (_, _IntBot()):
                return n1
            case (IntSet(s=s1), IntSet(s=s2)):
                return IntSet(s1 | s2)
        raise ValueError("Int.join")

    @staticmethod
    def meet(n1: IntVal, n2: IntVal) -> IntVal:
        match (n1, n2):
            case (_IntBot(), _) | (_, _IntBot()):
                return IntBot
            case (_IntTop(), _):
                return n2
            case (_, _IntTop()):
                return n1
            case (IntSet(s=s1), IntSet(s=s2)):
                inter = s1 & s2
                return IntBot if not inter else IntSet(inter)
        raise ValueError("Int.meet")

    @staticmethod
    def sub(n1: IntVal, n2: IntVal) -> IntVal:
        match (n1, n2):
            case (_IntBot(), _):
                return IntBot
            case (_, _IntBot()):
                return n1
            case (_IntTop(), _):
                return IntTop
            case (_, _IntTop()):
                return IntBot
            case (IntSet(s=s1), IntSet(s=s2)):
                s = frozenset(e for e in s1 if e not in s2)
                return IntBot if not s else IntSet(s)
        raise ValueError("Int.sub")

    @staticmethod
    def app_eq(n1: IntVal, n2: IntVal) -> IntVal:
        match (n1, n2):
            case (IntSet(s=s1), IntSet(s=s2)):
                s = frozenset(e for e in s1 if e in s2)
                return IntBot if not s else IntSet(s)
            case (_IntBot(), _):
                return IntBot
            case (_, _IntBot()):
                return IntBot
        raise ValueError("AbsValue.app_eq : not implemented")

    @staticmethod
    def app_ne(n1: IntVal, n2: IntVal) -> IntVal:
        match (n1, n2):
            case (IntSet(s=s1), IntSet(s=s2)):
                s = frozenset(e for e in s1 if e not in s2)
                return IntBot if not s else IntSet(s)
            case (_IntBot(), _):
                return IntBot
            case (_, _IntBot()):
                return IntBot
        raise ValueError("AbsValue.app_ne : not implemented")

    @staticmethod
    def app_slt(n1: IntVal, n2: IntVal) -> IntVal:
        match (n1, n2):
            case (IntSet(s=s1), IntSet(s=s2)):
                mn = min(s2)
                s = frozenset(e for e in s1 if e < mn)
                return IntBot if not s else IntSet(s)
            case (_IntBot(), _):
                return IntBot
            case (_, _IntBot()):
                return IntBot
        raise ValueError("AbsValue.app_slt : not implemented")

    @staticmethod
    def app_sge(n1: IntVal, n2: IntVal) -> IntVal:
        match (n1, n2):
            case (IntSet(s=s1), IntSet(s=s2)):
                mx = max(s2)
                s = frozenset(e for e in s1 if e >= mx)
                return IntBot if not s else IntSet(s)
            case (_IntBot(), _):
                return IntBot
            case (_, _IntBot()):
                return IntBot
        raise ValueError("AbsValue.app_sge : not implemented")

    @staticmethod
    def le(n1: IntVal, n2: IntVal) -> bool:
        match (n1, n2):
            case (_IntTop(), _IntTop()):
                return True
            case (_IntBot(), _IntBot()):
                return True
            case (_, _IntTop()) | (_IntBot(), _):
                return True
            case (_IntTop(), _) | (_, _IntBot()):
                return False
            case (IntSet(s=s1), IntSet(s=s2)):
                return s1 <= s2
        raise ValueError("Int.le")

    @staticmethod
    def widen(n1: IntVal, n2: IntVal) -> IntVal:
        if Int.le(n1, n2):
            return n2 if n1 == n2 else IntBot
        return n1

    class CompOp:
        @staticmethod
        def eq(n1: IntVal, n2: IntVal) -> IntVal:
            match (n1, n2):
                case (IntSet(s=s1), IntSet(s=s2)):
                    return Int.alpha(1) if s1 == s2 else Int.alpha(0)
                case _:
                    return Int.join(Int.alpha(0), Int.alpha(1))

        @staticmethod
        def ne(n1: IntVal, n2: IntVal) -> IntVal:
            match (n1, n2):
                case (IntSet(s=s1), IntSet(s=s2)):
                    return Int.alpha(0) if s1 == s2 else Int.alpha(1)
                case _:
                    return Int.join(Int.alpha(0), Int.alpha(1))

        @staticmethod
        def lt(n1: IntVal, n2: IntVal) -> IntVal:
            match (n1, n2):
                case (_IntBot(), _) | (_, _IntTop()):
                    return IntTop
                case (_IntTop(), _) | (_, _IntBot()):
                    return IntBot
                case (IntSet(s=s1), IntSet(s=s2)):
                    return Int.alpha(1) if max(s1) < min(s2) else Int.alpha(0)
            raise ValueError("Int.CompOp.lt")

        @staticmethod
        def le(n1: IntVal, n2: IntVal) -> IntVal:
            match (n1, n2):
                case (_IntBot(), _) | (_, _IntTop()):
                    return IntTop
                case (_IntTop(), _) | (_, _IntBot()):
                    return IntBot
                case (IntSet(s=s1), IntSet(s=s2)):
                    return Int.alpha(1) if max(s1) <= min(s2) else Int.alpha(0)
            raise ValueError("Int.CompOp.le")

        @staticmethod
        def gt(n1: IntVal, n2: IntVal) -> IntVal:
            match (n1, n2):
                case (_IntBot(), _) | (_, _IntTop()):
                    return IntTop
                case (_IntTop(), _) | (_, _IntBot()):
                    return IntBot
                case (IntSet(s=s1), IntSet(s=s2)):
                    return Int.alpha(1) if min(s1) > max(s2) else Int.alpha(0)
            raise ValueError("Int.CompOp.gt")

        @staticmethod
        def ge(n1: IntVal, n2: IntVal) -> IntVal:
            match (n1, n2):
                case (_IntBot(), _) | (_, _IntTop()):
                    return IntTop
                case (_IntTop(), _) | (_, _IntBot()):
                    return IntBot
                case (IntSet(s=s1), IntSet(s=s2)):
                    return Int.alpha(1) if min(s1) >= max(s2) else Int.alpha(0)
            raise ValueError("Int.CompOp.ge")

    class BinOp:
        @staticmethod
        def _lift(f):
            def go(n1: IntVal, n2: IntVal) -> IntVal:
                match (n1, n2):
                    case (_IntBot(), _) | (_, _IntBot()):
                        return IntBot
                    case (_IntTop(), _) | (_, _IntTop()):
                        return IntTop
                    case (IntSet(s=s1), IntSet(s=s2)):
                        return IntSet(frozenset(f(v, v2) for v in s1 for v2 in s2))
                raise ValueError("Int.BinOp")
            return go

        @staticmethod
        def add(n1: IntVal, n2: IntVal) -> IntVal:
            return Int.BinOp._lift(lambda a, b: a + b)(n1, n2)

        @staticmethod
        def sub(n1: IntVal, n2: IntVal) -> IntVal:
            return Int.BinOp._lift(lambda a, b: a - b)(n1, n2)

        @staticmethod
        def mul(n1: IntVal, n2: IntVal) -> IntVal:
            return Int.BinOp._lift(lambda a, b: a * b)(n1, n2)

        @staticmethod
        def div(n1: IntVal, n2: IntVal) -> IntVal:
            return Int.BinOp._lift(_trunc_div)(n1, n2)

        @staticmethod
        def rem(n1: IntVal, n2: IntVal) -> IntVal:
            return Int.BinOp._lift(_trunc_rem)(n1, n2)

        @staticmethod
        def shr(n1: IntVal, n2: IntVal) -> IntVal:
            return Int.BinOp._lift(lambda a, b: a >> int(b))(n1, n2)

        @staticmethod
        def logor(n1: IntVal, n2: IntVal) -> IntVal:
            return Int.BinOp._lift(lambda a, b: a | b)(n1, n2)

    @staticmethod
    def pp(n: IntVal) -> str:
        match n:
            case _IntTop():
                return "IntTop"
            case _IntBot():
                return "IntBot"
            case IntSet(s=s):
                return "{" + ", ".join(str(v) for v in sorted(s)) + "}"
        raise ValueError("Int.pp")


# --------------------------------------------------------------------------- #
# address lattice (note: pp uses "{x }" with a trailing space, matching the
# nested copy in absValue.ml; the standalone abs_addr.py uses "{x}")
# --------------------------------------------------------------------------- #
class AddrVal:
    __slots__ = ()


@dataclass(frozen=True)
class AddrSet(AddrVal):
    s: frozenset

    def __post_init__(self):
        object.__setattr__(self, "s", frozenset(self.s))


@dataclass(frozen=True)
class _AddrTop(AddrVal):
    pass


@dataclass(frozen=True)
class _AddrBot(AddrVal):
    pass


AddrTop = _AddrTop()
AddrBot = _AddrBot()


class Addr:
    bot = AddrBot
    top = AddrTop

    @staticmethod
    def le(v1: AddrVal, v2: AddrVal) -> bool:
        match (v1, v2):
            case (_, _AddrTop()) | (_AddrBot(), _):
                return True
            case (_AddrTop(), _) | (_, _AddrBot()):
                return False
            case (AddrSet(s=s1), AddrSet(s=s2)):
                return s1 <= s2
        raise ValueError("Addr.le")

    @staticmethod
    def join(v1: AddrVal, v2: AddrVal) -> AddrVal:
        match (v1, v2):
            case (_AddrTop(), _) | (_, _AddrTop()):
                return AddrTop
            case (_AddrBot(), _):
                return v2
            case (_, _AddrBot()):
                return v1
            case (AddrSet(s=s1), AddrSet(s=s2)):
                return AddrSet(s1 | s2)
        raise ValueError("Addr.join")

    @staticmethod
    def meet(v1: AddrVal, v2: AddrVal) -> AddrVal:
        match (v1, v2):
            case (_AddrBot(), _) | (_, _AddrBot()):
                return AddrBot
            case (_AddrTop(), _):
                return v2
            case (_, _AddrTop()):
                return v1
            case (AddrSet(s=s1), AddrSet(s=s2)):
                return AddrSet(s1 & s2)
        raise ValueError("Addr.meet")

    @staticmethod
    def alpha(n: str) -> AddrVal:
        return AddrSet(frozenset({n}))

    @staticmethod
    def fold(f, s: AddrVal, init):
        match s:
            case AddrSet(s=inner):
                acc = init
                for v in sorted(inner):
                    acc = f(v, acc)
                return acc
            case _:
                raise ValueError("fold Error")

    @staticmethod
    def min_elt(s: AddrVal):
        match s:
            case AddrSet(s=inner):
                return min(inner)
            case _:
                raise ValueError("fold Error")

    @staticmethod
    def pp(v: AddrVal) -> str:
        match v:
            case _AddrTop():
                return "AddrTop"
            case _AddrBot():
                return "AddrBot"
            case AddrSet(s=inner):
                return "".join("{%s }" % x for x in sorted(inner))
        raise ValueError("Addr.pp")


# --------------------------------------------------------------------------- #
# product domain
# --------------------------------------------------------------------------- #
class Abs:
    __slots__ = ()


@dataclass(frozen=True)
class AbsInt(Abs):
    v: IntVal


@dataclass(frozen=True)
class AbsAddr(Abs):
    v: AddrVal


@dataclass(frozen=True)
class _AbsTop(Abs):
    pass


@dataclass(frozen=True)
class _AbsBot(Abs):
    pass


AbsTop = _AbsTop()
AbsBot = _AbsBot()

bot = AbsBot
top = AbsTop


# product `elt` for alpha
@dataclass(frozen=True)
class IntLiteral:
    n: int


@dataclass(frozen=True)
class AddrLiteral:
    a: str


def pp(v: Abs) -> str:
    match v:
        case _AbsTop():
            return "AbsTop"
        case _AbsBot():
            return "AbsBot"
        case AbsInt(v=iv):
            return f"IntSet : {Int.pp(iv)}"
        case AbsAddr(v=av):
            return Addr.pp(av)
    raise ValueError("AbsValue.pp")


def le(v1: Abs, v2: Abs) -> bool:
    match (v1, v2):
        case (_AbsTop(), _AbsBot()):
            return False
        case (_AbsBot(), _):
            return True
        case (_, _AbsTop()):
            return True
        case (_AbsTop(), AbsInt(v=n2)):
            return Int.le(IntTop, n2)
        case (AbsInt(v=n1), _AbsBot()):
            return Int.le(n1, IntBot)
        case (AbsAddr(v=a1), AbsAddr(v=a2)):
            return Addr.le(a1, a2)
        case (AbsInt(v=n1), AbsInt(v=n2)):
            return Int.le(n1, n2)
    raise ValueError("<= error")


def join(v1: Abs, v2: Abs) -> Abs:
    match (v1, v2):
        case (_AbsTop(), _) | (_, _AbsTop()):
            return AbsTop
        case (_AbsBot(), _):
            return v2
        case (_, _AbsBot()):
            return v1
        case (AbsAddr(v=a1), AbsAddr(v=a2)):
            return AbsAddr(Addr.join(a1, a2))
        case (AbsInt(v=n1), AbsInt(v=n2)):
            return AbsInt(Int.join(n1, n2))
    raise ValueError(f"join error v1 : {pp(v1)}\nv2: {pp(v2)}\n")


def meet(v1: Abs, v2: Abs) -> Abs:
    match (v1, v2):
        case (_AbsBot(), _) | (_, _AbsBot()):
            return AbsBot
        case (_AbsTop(), _):
            return v2
        case (_, _AbsTop()):
            return v1
        case (AbsAddr(v=a1), AbsAddr(v=a2)):
            return AbsAddr(Addr.meet(a1, a2))
        case (AbsInt(v=n1), AbsInt(v=n2)):
            return AbsInt(Int.meet(n1, n2))
    raise ValueError("meet error")


def sub(v1: Abs, v2: Abs) -> Abs:
    match (v1, v2):
        case (_AbsTop(), _):
            return v2
        case (AbsInt(v=n1), AbsInt(v=n2)):
            return AbsInt(Int.sub(n1, n2))
    raise ValueError(f"sub error v1 : {pp(v1)}\nv2: {pp(v2)}\n")


def app_eq(v1: Abs, v2: Abs) -> Abs:
    match (v1, v2):
        case (_AbsTop(), _):
            return AbsTop
        case (_, _AbsTop()):
            return v1
        case (AbsInt(v=n1), AbsInt(v=n2)):
            return AbsInt(Int.app_eq(n1, n2))
        case (_AbsBot(), _):
            return AbsBot
    raise ValueError(f"sub_eq error v1 : {pp(v1)}\nv2: {pp(v2)}\n")


def app_ne(v1: Abs, v2: Abs) -> Abs:
    match (v1, v2):
        case (_AbsTop(), _):
            return AbsTop
        case (_, _AbsTop()):
            return v1
        case (AbsInt(v=n1), AbsInt(v=n2)):
            return AbsInt(Int.app_ne(n1, n2))
        case (_AbsBot(), _):
            return AbsBot
    raise ValueError(f"sub_ne error v1 : {pp(v1)}\nv2: {pp(v2)}\n")


def app_slt(v1: Abs, v2: Abs) -> Abs:
    match (v1, v2):
        case (AbsInt(v=n1), AbsInt(v=n2)):
            return AbsInt(Int.app_slt(n1, n2))
        case (_AbsBot(), _):
            return AbsBot
        case (_AbsTop(), _):
            return AbsTop
    raise ValueError(f"sub_slt error v1 : {pp(v1)}\nv2: {pp(v2)}\n")


def app_sge(v1: Abs, v2: Abs) -> Abs:
    match (v1, v2):
        case (AbsInt(v=n1), AbsInt(v=n2)):
            return AbsInt(Int.app_sge(n1, n2))
        case (_AbsBot(), _):
            return AbsBot
        case (_AbsTop(), _):
            return AbsTop
    raise ValueError(f"sub_sge error v1 : {pp(v1)}\nv2: {pp(v2)}\n")


def alpha_int(n: int) -> Abs:
    return AbsInt(Int.alpha(n))


def alpha_addr(a: str) -> Abs:
    return AbsAddr(Addr.alpha(a))


def alpha(literal, _str: str = "") -> Abs:
    match literal:
        case IntLiteral(n=n):
            return alpha_int(n)
        case AddrLiteral(a=a):
            return alpha_addr(a)
    raise ValueError("alpha")


def widen(v1: Abs, v2: Abs) -> Abs:
    match (v1, v2):
        case (_, _AbsBot()):
            return v1
        case (_AbsBot(), _):
            return v2
        case (_AbsTop(), _):
            return AbsTop
        case (_, _AbsTop()):
            return AbsTop
        case (AbsInt(v=n1), AbsInt(v=n2)):
            return AbsInt(Int.widen(n1, n2))
        case (AbsAddr(), AbsAddr()):
            return v1
    raise ValueError("widen error")


_INT01 = AbsInt(Int.join(Int.alpha(0), Int.alpha(1)))


def binop(op: Op, n1: Abs, n2: Abs, _str: str = "") -> Abs:
    def _int(f):
        match (n1, n2):
            case (_AbsBot(), _) | (_, _AbsBot()):
                return AbsBot
            case (_AbsTop(), _) | (_, _AbsTop()):
                return AbsTop
            case (AbsInt(v=v1), AbsInt(v=v2)):
                return AbsInt(f(v1, v2))
            case _:
                raise ValueError(f"BinOp {op} Error")

    match op:
        case Op.Add:
            return _int(Int.BinOp.add)
        case Op.Sub:
            return _int(Int.BinOp.sub)
        case Op.Mul:
            return _int(Int.BinOp.mul)
        case Op.UDiv | Op.SDiv:
            return _int(Int.BinOp.div)
        case Op.URem | Op.SRem:
            return _int(Int.BinOp.rem)
        case Op.AShr:
            return _int(Int.BinOp.shr)
        case Op.Or:
            return _int(Int.BinOp.logor)
        case _:
            return AbsBot


def compop(op: Cond, n1: Abs, n2: Abs, _str: str = "") -> Abs:
    # Eq has no Bot/Top guard (commented out in the OCaml).
    match op:
        case Cond.Eq:
            match (n1, n2):
                case (AbsInt(v=v1), AbsInt(v=v2)):
                    return AbsInt(Int.CompOp.eq(v1, v2))
                case _:
                    return _INT01
        case Cond.Ne:
            match (n1, n2):
                case (_AbsBot(), _) | (_, _AbsBot()):
                    return AbsBot
                case (_AbsTop(), _) | (_, _AbsTop()):
                    return AbsTop
                case (AbsInt(v=v1), AbsInt(v=v2)):
                    return AbsInt(Int.CompOp.ne(v1, v2))
                case _:
                    return _INT01
        case Cond.Sgt:
            match (n1, n2):
                case (AbsInt(v=v1), AbsInt(v=v2)):
                    return AbsInt(Int.CompOp.lt(v1, v2))
                case _:
                    return _INT01
        case Cond.Sge:
            match (n1, n2):
                case (AbsInt(v=v1), AbsInt(v=v2)):
                    return AbsInt(Int.CompOp.le(v1, v2))
                case _:
                    return _INT01
        case Cond.Slt:
            match (n1, n2):
                case (AbsInt(v=v1), AbsInt(v=v2)):
                    return AbsInt(Int.CompOp.lt(v2, v1))
                case _:
                    return _INT01
        case Cond.Sle:
            match (n1, n2):
                case (AbsInt(v=v1), AbsInt(v=v2)):
                    return AbsInt(Int.CompOp.le(v2, v1))
                case _:
                    return _INT01
        case _:
            return AbsBot
