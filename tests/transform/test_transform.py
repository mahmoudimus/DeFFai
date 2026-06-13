import llvmlite.binding as llvm

from deffai.transform.transform import transform_module
from deffai.ir import bbpool
from deffai.ir import inst as I
from deffai.ir import term as Tm
from deffai.ir import metadata as M
from deffai.ir.op import Op
from deffai.ir.cond import Cond


SWITCH_LL = """
define i32 @f(i32 %a) {
entry:
  %c = add i32 %a, 1
  %t = icmp slt i32 %c, 10
  switch i32 %c, label %def [ i32 1, label %one
                              i32 2, label %two ]
one:
  ret i32 1
two:
  ret i32 2
def:
  ret i32 0
}
"""

BR_LL = """
define i32 @g(i32 %x) {
entry:
  %p = alloca i32
  store i32 %x, ptr %p
  %v = load i32, ptr %p
  %c = icmp eq i32 %v, 0
  br i1 %c, label %yes, label %no
yes:
  ret i32 1
no:
  ret i32 0
}
"""


def setup_function(_):
    bbpool.reset()


def test_lift_switch_function():
    mod = transform_module(llvm.parse_assembly(SWITCH_LL))
    fname = next(iter(mod.function_map))
    f = mod.function_map[fname]
    assert f.entry == fname + "#entry"

    entry = bbpool.find(fname + "#entry", bbpool.pool)
    assert len(entry.stmts) == 2                       # switch terminator excluded
    assert isinstance(entry.stmts[0].inst, I.BinaryOp)
    assert entry.stmts[0].inst.op == Op.Add
    assert isinstance(entry.stmts[1].inst, I.ICmp)
    assert entry.stmts[1].inst.cond == Cond.Slt

    assert isinstance(entry.term, Tm.Switch)
    assert len(entry.term.succ) == 2
    # cfg successors: [default, case1, case2]
    assert f.cfg[fname + "#entry"] == [fname + "#def", fname + "#one", fname + "#two"]
    assert f.cfg[fname + "#one"] == [fname + "#exit"]


def test_lift_conditional_branch_and_aliases():
    mod = transform_module(llvm.parse_assembly(BR_LL))
    fname = next(iter(mod.function_map))
    f = mod.function_map[fname]

    entry = bbpool.find(fname + "#entry", bbpool.pool)
    assert [type(s.inst).__name__ for s in entry.stmts] == ["Alloc", "Store", "Load", "ICmp"]
    assert isinstance(entry.term, Tm.CondBr)
    # cfg edge order is [true, false]
    assert f.cfg[fname + "#entry"] == [fname + "#yes", fname + "#no"]

    # metadata: load -> Pointer alias, icmp -> Predicate alias
    assert isinstance(f.metadata, M.Meta)
    alias = f.metadata.alias
    icmp_name = fname + "%c"
    load_name = fname + "%v"
    assert isinstance(M.Alias.find(icmp_name, alias), M.Predicate)
    assert M.Alias.find(icmp_name, alias).cond == Cond.Eq
    assert isinstance(M.Alias.find(load_name, alias), M.Pointer)


def test_exit_block_present():
    mod = transform_module(llvm.parse_assembly(BR_LL))
    fname = next(iter(mod.function_map))
    assert bbpool.mem(fname + "#exit", bbpool.pool)
    assert isinstance(bbpool.find(fname + "#exit", bbpool.pool).term, Tm.Exit)
