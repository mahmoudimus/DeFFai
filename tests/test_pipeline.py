"""End-to-end Phase 1 on a small control-flow-flattened function."""
import llvmlite.binding as llvm

from deffai.fla import fla_analyzer, ccm, ctg, flactxt, export


# A minimal OLLVM-style flattened function: a dispatcher switch on a state
# variable (%s), each real block setting the next state then re-entering dispatch.
FLAT_LL = """
define i32 @f(i32 %n) {
entry:
  %s = alloca i32
  store i32 0, ptr %s
  br label %dispatch
dispatch:
  %sv = load i32, ptr %s
  switch i32 %sv, label %end [ i32 0, label %b0
                               i32 1, label %b1 ]
b0:
  store i32 1, ptr %s
  br label %dispatch
b1:
  store i32 2, ptr %s
  br label %dispatch
end:
  ret i32 %n
}
"""


def test_pipeline_runs_and_recovers_cfg(tmp_path):
    module = llvm.parse_assembly(FLAT_LL)
    dot = str(tmp_path / "ctg.dot")
    # k=1, loop threshold=10
    fla_analyzer.analyze("f", 1, 10, "", module, dot_path=dot)

    # CCM recovered at least the empty (initial) context, and it contains real
    # blocks (keyed by LLVM block name = the `loc` field).
    empty = flactxt.empty()
    assert empty in ccm.ccm_
    sub_empty = ccm.ccm_[empty]
    assert "entry" in sub_empty
    assert sub_empty["entry"] == ["dispatch"]

    # The recovered-CFG JSON is well-formed and lists the empty context.
    j = export.recovered_cfg_json()
    assert "[]" in j["contexts"]
    assert isinstance(j["subcfgs"]["[]"], dict)

    # CTG dot file was written.
    import os
    assert os.path.exists(dot)


def test_pipeline_is_idempotent_across_runs():
    # reset() at the start of analyze() must make repeated runs deterministic.
    module = llvm.parse_assembly(FLAT_LL)
    fla_analyzer.analyze("f", 1, 10, "", module, dot_path="/tmp/_deffai_ctg1.dot")
    first = export.recovered_cfg_json()
    module2 = llvm.parse_assembly(FLAT_LL)
    fla_analyzer.analyze("f", 1, 10, "", module2, dot_path="/tmp/_deffai_ctg2.dot")
    second = export.recovered_cfg_json()
    assert first == second
