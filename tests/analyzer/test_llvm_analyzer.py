"""End-to-end fixpoint on a tiny two-block function: e (%c = 2+3; br b) -> b (ret)."""
from deffai.analyzer import llvm_analyzer as A
from deffai.analyzer import states as States
from deffai.analyzer import env
from deffai.fla import flactxt
from deffai.fla.abs_memory import AbstractMemory as Mem
from deffai.fla.abs_value import AbsInt, IntSet
from deffai.ir import bbpool
from deffai.ir.basicblock import Basicblock
from deffai.ir.function_ import Function
from deffai.ir.module_ import Module
from deffai.ir.stmt import Stmt
from deffai.ir import inst as I
from deffai.ir.op import Op
from deffai.ir.term import Br, Ret
from deffai.ir.expr import ConstInt, Name, TypedVar
from deffai.ir.type_ import Integer, Label


def _reset():
    bbpool.reset()
    env.reset()
    flactxt.reset()
    A.reset()


def test_two_block_fixpoint():
    _reset()
    flactxt.set_size(2)

    s0 = Stmt("e", 0, I.BinaryOp("%c", Op.Add, ConstInt(Integer(32), 2),
                                 ConstInt(Integer(32), 3), Integer(32)))
    e = Basicblock("f", "e", (s0,), Br("e", Name(TypedVar(Label, "b"))), "e")
    b = Basicblock("f", "b", (), Ret("b", ConstInt(Integer(32), 0)), "b")
    bbpool.pool = bbpool.add("e", e, bbpool.pool)
    bbpool.pool = bbpool.add("b", b, bbpool.pool)

    cfg = {"e": ["b"], "b": []}
    func = Function("f", cfg, (), entry="e")
    module = Module({"f": func}, ())

    A.init(module)
    entry = bbpool.find("e", bbpool.pool)
    init_states = States.update((entry, flactxt.empty()), Mem.empty(), States.empty())

    A.analyze(entry, init_states)

    empty_ctxt = flactxt.empty()
    # both blocks reached under the empty context
    assert States.mem((e, empty_ctxt), A.summary)
    assert States.mem((b, empty_ctxt), A.summary)
    # b's pre-transfer memory carries e's computed %c = 5 at address "e00"
    mem_at_b = States.find_mem((b, empty_ctxt), A.summary)
    assert Mem.find("e00", mem_at_b) == AbsInt(IntSet({5}))
