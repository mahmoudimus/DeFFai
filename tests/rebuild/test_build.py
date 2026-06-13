"""End-to-end Phase 2: rebuild a de-flattened, verifiable .ll from a flattened fn."""
import re

import llvmlite.binding as llvm

from deffai.rebuild import build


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


def _rebuild(tmp_path):
    return build.rebuild("f", 1, 10, "", llvm.parse_assembly(FLAT_LL),
                         dot_path=str(tmp_path / "ctg.dot"))


def test_rebuild_emits_valid_verified_ll(tmp_path):
    ll = _rebuild(tmp_path)
    parsed = llvm.parse_assembly(ll)
    parsed.verify()                       # raises if invalid
    assert 'define i32 @"f"' in ll


def test_rebuild_is_deflattened(tmp_path):
    ll = _rebuild(tmp_path)
    # context-sensitive de-flattening duplicates the dispatcher per context:
    # the empty-context "dispatch" plus per-context copies like "(1:0)dispatch".
    assert ll.count("dispatch") >= 3
    assert "(1:0)" in ll and "(1:1)" in ll
    # real per-context blocks are present (b0 reached as case 0's body, etc.)
    assert "b0" in ll and "b1" in ll


def test_rebuild_reaches_blocks_by_real_edges(tmp_path):
    ll = _rebuild(tmp_path)
    # the entry switch routes to the context entries (b0 for state 0, b1 for state 1)
    m = re.search(r"switch i32 %\"sv\".*?\[(.*?)\]", ll, re.S)
    assert m is not None
    cases = m.group(1)
    assert "b0" in cases and "b1" in cases


def test_rebuild_is_idempotent(tmp_path):
    first = _rebuild(tmp_path)
    second = _rebuild(tmp_path)
    assert first == second
