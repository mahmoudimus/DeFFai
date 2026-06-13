import llvmlite.binding as llvm

from deffai.transform.transform import transform_module
from deffai.transform import transform3, transform4
from deffai.ir import bbpool
from deffai.ir import inst as I
from deffai.ir import term as Tm
from deffai.ir.expr import ConstInt
from deffai.ir.type_ import Integer


BR_LL = """
define i32 @g(i32 %x) {
entry:
  %c = icmp eq i32 %x, 0
  br i1 %c, label %yes, label %no
yes:
  ret i32 1
no:
  ret i32 0
}
"""

SWITCH_LL = """
define i32 @f(i32 %a, i32 %s) {
entry:
  %dead = add i32 %a, 1
  switch i32 %s, label %def [ i32 1, label %one ]
one:
  ret i32 1
def:
  ret i32 0
}
"""


def setup_function(_):
    bbpool.reset()
    transform4.reset()


def test_transform3_inserts_prune_blocks_for_condbr():
    m = transform_module(llvm.parse_assembly(BR_LL))
    fname = next(iter(m.function_map))
    m = transform3.add_prune_node(m)
    f = m.function_map[fname]
    entry = fname + "#entry"

    assert f.cfg[entry] == [entry + "#prune_true", entry + "#prune_false"]
    assert f.cfg[entry + "#prune_true"] == [fname + "#yes"]
    assert f.cfg[entry + "#prune_false"] == [fname + "#no"]

    pt = bbpool.find(entry + "#prune_true", bbpool.pool)
    assert isinstance(pt.stmts[0].inst, I.Prune)
    assert pt.stmts[0].inst.cond == fname + "%c"
    assert pt.stmts[0].inst.value == ConstInt(Integer(1), 1)
    assert isinstance(pt.term, Tm.Br)


def test_transform4_prunes_unrelated_stmts_keeps_switch():
    m = transform_module(llvm.parse_assembly(SWITCH_LL))
    fname = next(iter(m.function_map))
    m = transform3.add_prune_node(m)
    transform4.transform_fla(m, "")

    entry = bbpool.find(fname + "#entry", bbpool.pool)
    assert entry.stmts[0].inst is I.Other          # %dead pruned away
    assert isinstance(entry.term, Tm.Switch)        # dispatcher switch kept

    # switch variable %s seeded the FLA set
    assert (fname + "i32%s") in transform4.s

    # a switch prune block keeps its Prune stmt; its Br terminator -> Other
    pb = bbpool.find(fname + "#entry#prune_i32 1", bbpool.pool)
    assert isinstance(pb.stmts[0].inst, I.Prune)
    assert pb.term is Tm.Other
