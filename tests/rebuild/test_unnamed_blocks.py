"""Regression: real clang -O0 IR uses unnamed/numbered blocks and SSA values
(llvmlite `.name` == "" for all of them). The lifter and origfn must identify
them from the printed text, not `.name`, or every block collapses to "entry".
"""
import llvmlite.binding as llvm

from deffai.transform.transform import transform_module
from deffai.transform import transform4
from deffai.ir import bbpool
from deffai.rebuild import build, origfn


# A single memory-state dispatcher with NUMBERED blocks (no textual labels),
# the shape clang -O0 emits.
NUMBERED_LL = """
define i32 @f(i32 %0) {
  %2 = alloca i32, align 4
  store i32 0, ptr %2, align 4
  br label %3
3:
  %4 = load i32, ptr %2, align 4
  switch i32 %4, label %7 [ i32 0, label %5
                            i32 1, label %6 ]
5:
  store i32 1, ptr %2, align 4
  br label %3
6:
  store i32 2, ptr %2, align 4
  br label %3
7:
  ret i32 %0
}
"""


def test_lifter_keeps_all_numbered_blocks():
    bbpool.reset()
    mod = transform_module(llvm.parse_assembly(NUMBERED_LL))
    fname = next(iter(mod.function_map))
    f = mod.function_map[fname]
    # entry + 3,5,6,7 + synthetic exit  (NOT collapsed to a single "entry")
    locs = {bbpool.find(k, bbpool.pool).loc for k in f.cfg}
    assert {"entry", "3", "5", "6", "7"} <= locs


def test_rebuild_numbered_blocks_verifies():
    m = llvm.parse_assembly(NUMBERED_LL)
    ll = build.rebuild("f", 1, 20, "", m, dot_path="/tmp/_num_ctg.dot")
    llvm.parse_assembly(ll).verify()
    # the dispatcher's two real states were recovered as distinct blocks
    assert "(1:0)" in ll and "(1:1)" in ll


def test_origfn_text_identity_for_numbered_values():
    fn = origfn.read_function(llvm.parse_assembly(NUMBERED_LL).get_function("f"))
    # numbered block "3" is present (would be "entry" under the .name bug)
    assert "3" in fn.blocks_by_loc
    # numbered SSA load %4 is indexed by its text name
    assert "%4" in fn.def_by_name and fn.def_by_name["%4"].opcode == "load"
