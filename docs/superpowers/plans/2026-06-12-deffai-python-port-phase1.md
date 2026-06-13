# DeFFai Python Port — Phase 1 (Analysis) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Faithfully port the analysis half of DeFFai (lift LLVM → IR, AST passes, abstract-interpretation fixpoint, CCM/CTG recovery) to Python, producing the recovered de-flattened control flow (CCM/CTG text dumps + CFG dot/JSON).

**Architecture:** Structure-preserving 1:1 port of the OCaml modules (functors collapsed to concrete classes; `ref` globals → module-level state; `Z.t` → Python `int`; `Format` printers → `pp()`/`__str__`). LLVM is read-only in Phase 1, isolated behind a single `llvm_read.py` shim over `llvmlite` (the OCaml already parses `string_of_llvalue` text, which maps to `str(ValueRef)`). Validation is golden-output from the OCaml plus pytest unit tests on the LLVM-free modules.

**Tech Stack:** Python 3.11–3.13 (venv, because llvmlite wheels lag CPython 3.14), pytest, llvmlite (only for the lifter `transform` + `util`; the rest is pure Python).

**Source of truth:** the adjacent OCaml at `src/` and `transformer/`. Each task names the exact OCaml file(s) it ports and the exact Python target. "Faithful" means same data shapes, same control flow, same output text. Where an OCaml-ism needs a deliberate Python choice, the task spells it out and gives the code.

---

## File structure (created by this plan)

```
deffai/__init__.py
deffai/ir/{__init__,type_,op,cond,expr,stmt,term,inst,metadata,global_,basicblock,bbpool,cfg,function_,module_}.py
deffai/util/{__init__,util,pp,dot,to_dot}.py
deffai/llvm_read.py
deffai/transform/{__init__,transform,transform2,transform3,transform4,transform_meta,transform_select}.py
deffai/analyzer/{__init__,abstract_domain,abstract_memory,context,env,graph,states,icfg,llvm_analyzer}.py
deffai/fla/{__init__,abs_addr,abs_value,abs_memory,tf,flactxt,ccm,ctg,fla_analyzer}.py
deffai/__main__.py
tests/...            # mirrors the package; one test module per source module
pyproject.toml
README_port.md       # how to run + how to generate golden outputs
```

Mutable global state (faithful to OCaml `ref`s) lives at module scope:
`bbpool.pool`, `cfg.visit`/`cfg.visit_`, `env.env`, `ccm.pool`/`ccm.ccm_`,
`ctg.ctg`/`ctg.contexts`, `flactxt.size`/`fname`/`current`/`label`,
`llvm_analyzer.summary`. Each provides a `reset()` for test isolation.

---

## Task 0: Project skeleton + test infra

**Files:**
- Create: `pyproject.toml`, `deffai/__init__.py`, all package `__init__.py`, `tests/__init__.py`, `README_port.md`

- [ ] **Step 1:** Create a 3.11–3.13 venv and install tooling.

```bash
# pick an available interpreter; 3.13 preferred
python3.13 -m venv .venv || python3.12 -m venv .venv || python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -U pip pytest
```

- [ ] **Step 2:** Write `pyproject.toml`.

```toml
[project]
name = "deffai"
version = "0.0.1"
requires-python = ">=3.11"

[tool.pytest.ini_options]
testpaths = ["tests"]

[tool.setuptools.packages.find]
include = ["deffai*"]
```

- [ ] **Step 3:** Create empty `deffai/__init__.py` and the per-subpackage `__init__.py` files. Add a placeholder test:

```python
# tests/test_smoke.py
def test_imports():
    import deffai  # noqa: F401
```

- [ ] **Step 4:** Run `pytest -q`. Expected: 1 passed.
- [ ] **Step 5:** Commit: `git add -A && git commit -m "chore: python port skeleton + pytest"`.

---

## Task 1: IR primitive types — `type_`, `op`, `cond`

Ports `src/ir/type.ml`, `op.ml`, `cond.ml`. Pure data; no LLVM.

**Files:** Create `deffai/ir/type_.py`, `op.py`, `cond.py`; Test `tests/ir/test_type.py`, `test_op.py`, `test_cond.py`.

Translation: OCaml variant types → a small tagged class hierarchy or
`enum.Enum` (for `op`/`cond`, which are flat enums) and a frozen dataclass union
for `type_` (which carries fields). `Type.get_bitwidth`/`get_size` and the
`to_string`/`pp` functions port directly.

- [ ] **Step 1 (test first, `op`/`cond`):**

```python
# tests/ir/test_op.py
from deffai.ir.op import Op
def test_to_string(): assert Op.Add.to_string() == "add"
```
```python
# tests/ir/test_cond.py
from deffai.ir.cond import Cond
def test_to_string(): assert Cond.Eq.to_string() == "eq"
```

- [ ] **Step 2:** Run both; expect FAIL (module missing).
- [ ] **Step 3:** Implement `op.py` and `cond.py` as `enum.Enum` with a
  `to_string()` and `pp()` matching the OCaml `to_string`/`pp` exactly (copy the
  23 `Op` variants and 10 `Cond` variants from `op.ml`/`cond.ml`).
- [ ] **Step 4 (test first, `type_`):**

```python
# tests/ir/test_type.py
from deffai.ir.type_ import Integer, Pointer, Vector, get_bitwidth, get_size
def test_bitwidth(): assert get_bitwidth(Integer(32)) == 32
def test_vector_size(): assert get_size(Vector(4, Integer(8))) == 4
```

- [ ] **Step 5:** Implement `type_.py`: frozen dataclasses `Integer(bitwidth)`,
  `Float`, `Double`, `Pointer(ty)`, `Vector(size, ty)`, `Array(size, ty)`,
  `Label`, `Void`, `Undef`; module functions `get_bitwidth`, `get_size`, `pp`
  faithful to `type.ml`.
- [ ] **Step 6:** Run `pytest tests/ir -q`; expect PASS.
- [ ] **Step 7:** Commit: `feat(ir): port type/op/cond`.

---

## Task 2: IR expressions + instructions — `expr`, `stmt`, `term`, `inst`, `metadata`, `global_`

Ports `expr.ml`, `stmt.ml`, `term.ml`, `inst.ml`, `metadata.ml`, `global.ml`.
Pure data. `Z.t` constants → Python `int`.

**Files:** Create those 6 modules under `deffai/ir/`; Test `tests/ir/test_expr.py`, `test_inst.py`, `test_term.py`, `test_metadata.py`.

- [ ] **Step 1 (test first):**

```python
# tests/ir/test_expr.py
from deffai.ir.type_ import Integer
from deffai.ir.expr import ConstInt, Name, TypedVar, typed_var_of_expr, get_type
def test_typed_var():
    e = Name(TypedVar(Integer(64), "%x"))
    assert typed_var_of_expr(e).name == "%x"
def test_get_type_constint():
    assert get_type(ConstInt(Integer(32), 7)) == Integer(32)
```

- [ ] **Step 2:** Run; expect FAIL.
- [ ] **Step 3:** Implement `expr.py` faithful to `expr.ml` (already read): frozen
  dataclasses `TypedVar(ty,name)`, `ConstInt(ty, value:int)`, `ConstFP(ty,value)`,
  `Name(TypedVar)`, `Vector(ty,value:list)`, `Array(ty,value:list)`, `Void(ty)`,
  `Undef`; functions `typed_var_of_expr`, `get_type`, `pp`.
- [ ] **Step 4:** Implement `inst.py` (`BinaryOp{name,op,operand0,operand1,ty}`,
  `Alloc`, `Store`, `Load`, `ICmp`, `Select`, `ReturnSite`, `Call`,
  `GetElementPtr`, `BitCast`, `Sext`, `Zext`, `Prune`, `NPrune`, `Trunc`,
  `Other`), `term.py` (`Br`, `CondBr`, `Switch{cond,default_succ,succ:list[(case,succ)]}`,
  `Ret`, `Exit`, `CallSite`, `Other`), `stmt.py` (`Loc`, `Stmt{bb_name,index,inst,loc}`),
  `metadata.py` (`Alias` map: `Pointer(expr)` | `Predicate{cond,op0,op1}`; `Meta`/`Empty`),
  `global_.py` (`Global{name,ty,value}`). All `pp` methods faithful to OCaml.
- [ ] **Step 5:** Tests for `inst`, `term`, `metadata` (construct + `pp` string
  matches the OCaml printer for a representative instance — copy expected strings
  from the OCaml `pp` source).
- [ ] **Step 6:** Run `pytest tests/ir -q`; PASS.
- [ ] **Step 7:** Commit: `feat(ir): port expr/stmt/term/inst/metadata/global`.

---

## Task 3: IR containers — `basicblock`, `bbpool`, `cfg`, `function_`, `module_`

Ports `basicblock.ml`, `bbpool.ml`, `cfg.ml`, `function.ml`, `module.ml`.
`bbpool.pool` and `cfg.visit`/`visit_` are **module-level mutable globals**.

**Files:** Create those 5 modules; Test `tests/ir/test_cfg.py`, `test_bbpool.py`, `test_module.py`.

- [ ] **Step 1 (test first, cfg traversal):**

```python
# tests/ir/test_cfg.py
from deffai.ir import cfg
def test_entry_and_succ():
    g = cfg.empty()
    g = cfg.add("A", ["B"], g); g = cfg.add("B", [], g)
    assert cfg.entry(g) == "A"          # entry = node with no predecessors
    assert cfg.find("A", g) == ["B"]
```

- [ ] **Step 2:** Run; FAIL.
- [ ] **Step 3:** Implement `cfg.py` as dict `{bb_name: [succ_names]}` with
  `empty/find/add/fold/iter/mem/map`, plus `next(bb, g)`, `entry(g)`,
  `iter_from_entry(f, start, g)`, `iter_cfg(f, start, g)`, `pp`. `visit`/`visit_`
  module-level sets with `reset()`. Faithful to `cfg.ml` (already read).
- [ ] **Step 4:** Implement `basicblock.py` (`Basicblock{func_name,bb_name,stmts,term,loc}`),
  `bbpool.py` (module-level `pool: dict[str, Basicblock]` + `empty/find/add/iter/fold/mem`,
  `find_bb`, `find_bb_from_pool`, `reset()`), `function_.py`
  (`Function{function_name,cfg,params,metadata,entry}`, `iter`), `module_.py`
  (`Module{function_map,globals}` + `empty/add/fold/iter/main/find/next/pp`).
- [ ] **Step 5:** Tests for `bbpool` add/find and `module_.find` prefix lookup.
- [ ] **Step 6:** Run `pytest tests/ir -q`; PASS.
- [ ] **Step 7:** Commit: `feat(ir): port basicblock/bbpool/cfg/function/module`.

---

## Task 4: Abstract domains — `abs_addr`, `abs_value`

Ports `transformer/absAddr.ml` and `absValue.ml` (492 lines — the largest
module). Pure lattice math; `Z.t` → `int`. No LLVM.

**Files:** Create `deffai/fla/abs_addr.py`, `abs_value.py`; Test `tests/fla/test_abs_value.py`, `test_abs_addr.py`.

- [ ] **Step 1 (test first, integer join + binop):**

```python
# tests/fla/test_abs_value.py
from deffai.fla.abs_value import AbsInt, IntSet, IntTop, IntBot, BinOp
from deffai.ir.op import Op
def test_join_intsets():
    a = AbsInt(IntSet({1,2})); b = AbsInt(IntSet({2,3}))
    assert a.join(b) == AbsInt(IntSet({1,2,3}))
def test_binop_add():
    a = AbsInt(IntSet({1})); b = AbsInt(IntSet({2}))
    assert BinOp.apply(Op.Add, a, b) == AbsInt(IntSet({3}))
```

- [ ] **Step 2:** Run; FAIL.
- [ ] **Step 3:** Implement `abs_addr.py`: `AddrTop | AddrSet(frozenset[str]) | AddrBot`
  with `bot/top/le/join/meet/alpha/fold/min_elt/pp` (faithful to `absAddr.ml`).
- [ ] **Step 4:** Implement `abs_value.py`: nested `AbsInt` (`IntTop | IntSet(frozenset[int]) | IntBot`
  with `CompOp` → {0,1} sets and `BinOp` → +,-,*,/,%,>>,logor) and the product
  `t = AbsTop | AbsAddr(..) | AbsInt(..) | AbsBot` with `le/join/meet/widen/alpha/binop/compop/pp`.
  Copy semantics **exactly** from `absValue.ml`; sets are `frozenset`. Keep set
  cardinality bounds identical (where the OCaml drops to `IntTop` on growth).
- [ ] **Step 5:** Tests for `compop` (eq/ne/slt → {0,1}/{0}/{1}), `widen` to top,
  `meet`, and a representative `binop` for each operator.
- [ ] **Step 6:** Run `pytest tests/fla -q`; PASS.
- [ ] **Step 7:** Commit: `feat(fla): port abs_addr/abs_value`.

---

## Task 5: Memory + domain interface — `abstract_domain`, `abstract_memory`, `abs_memory`, `env`

Ports `analyzer/abstractDomain.ml`, `abstractMemory.ml`, `transformer/absMemory.ml`,
`analyzer/env.ml`. The `Make(AbsVal)` functor collapses to a concrete
`AbstractMemory` over `abs_value`.

**Files:** Create `deffai/analyzer/abstract_domain.py` (ABC), `abstract_memory.py`,
`deffai/fla/abs_memory.py`, `deffai/analyzer/env.py`; Test `tests/analyzer/test_abstract_memory.py`, `test_env.py`.

- [ ] **Step 1 (test first):**

```python
# tests/analyzer/test_abstract_memory.py
from deffai.fla.abs_memory import AbstractMemory as Mem
from deffai.fla.abs_value import AbsInt, IntSet
def test_update_find():
    m = Mem.empty()
    m2 = Mem.update("%x", AbsInt(IntSet({5})), m)
    assert Mem.find("%x", m2) == AbsInt(IntSet({5}))
def test_join_memories():
    a = Mem.update("%x", AbsInt(IntSet({1})), Mem.empty())
    b = Mem.update("%x", AbsInt(IntSet({2})), Mem.empty())
    assert Mem.find("%x", a.join(b)) == AbsInt(IntSet({1,2}))
```

- [ ] **Step 2:** Run; FAIL.
- [ ] **Step 3:** Implement `abstract_domain.py` as an ABC documenting
  `bot/top/le/join/meet/widen/alpha/binop/compop/pp` (interface only).
- [ ] **Step 4:** Implement `abstract_memory.py` `AbstractMemory`: states
  `MemBot` vs `Mem(dict[str, AbsVal])`; `empty/bot/is_bot/find_opt/find/update/le/join/meet/widen/pp`
  faithful to `abstractMemory.ml` (unknown key → `top`, `MemBot` → `bot`). Parameterize
  the value domain by import (concrete) — `abs_memory.py` is just
  `from deffai.analyzer.abstract_memory import AbstractMemory` bound to `abs_value`.
- [ ] **Step 5:** Implement `env.py`: module-level `env: dict[str,str]` with
  `empty/find(default)/add/iter/mem/pp/reset` (faithful to `env.ml`).
- [ ] **Step 6:** Run `pytest tests/analyzer -q`; PASS.
- [ ] **Step 7:** Commit: `feat(analyzer): port domain interface + abstract memory + env`.

---

## Task 6: FLA context — `flactxt`

Ports `transformer/flaCtxt2.ml` (already read). **Must be an immutable, hashable
value type** (list of `str→Cond/Empty` maps) — CCM/CTG/States/rebuild all key on
it. `size`/`fname`/`current`/`label` are module-level globals.

**Files:** Create `deffai/fla/flactxt.py`; Test `tests/fla/test_flactxt.py`.

- [ ] **Step 1 (test first, hashability + push_back bound):**

```python
# tests/fla/test_flactxt.py
from deffai.fla import flactxt
from deffai.fla.flactxt import FlaCtxt, Cond
def test_hashable_structural_equality():
    a = FlaCtxt(( ( ("bb1", Cond("3")), ), ))
    b = FlaCtxt(( ( ("bb1", Cond("3")), ), ))
    assert a == b and hash(a) == hash(b)
    assert len({a, b}) == 1            # usable as set/dict key
def test_push_back_bounded_by_size():
    flactxt.set_size(2)
    c = flactxt.empty()
    for i in range(3):
        c = flactxt.push_back({f"bb{i}": Cond(str(i))}, c)
    assert len(c.frames) == 2          # bounded; oldest dropped
```

- [ ] **Step 2:** Run; FAIL.
- [ ] **Step 3:** Implement `flactxt.py`: `Cond(str)` / `Empty` elements; a frozen
  `FlaCtxt` wrapping `frames: tuple[tuple[tuple[str, Elt], ...], ...]` (each frame
  a sorted tuple of items so equality/hash is structural and order-independent,
  matching OCaml `Map` structural compare). Functions: `empty`, `set_size`,
  `push_back` (drop oldest when `len == size`, return `[]` when `size==0`),
  `get_tf`, `get_value`, `is_default`, `apply(bb, next_bb_list, ctxt, mem)`, `pp`.
  Globals `size`, `fname`, `current`, `label` + `reset()`. Faithful to `flaCtxt2.ml`.
- [ ] **Step 4:** Tests for `apply` over a `Switch` term (derives successor
  contexts from the abstract value of the switch cond — construct a small
  `Basicblock` + memory and assert the `(next_bb, ctxt)` pairs).
- [ ] **Step 5:** Run `pytest tests/fla -q`; PASS.
- [ ] **Step 6:** Commit: `feat(fla): port flactxt as hashable value type`.

---

## Task 7: Transfer function — `tf`

Ports `transformer/tF.ml`. Depends on `expr`, `abs_memory`, `abs_value`,
`metadata`, `env`. No LLVM.

**Files:** Create `deffai/fla/tf.py`; Test `tests/fla/test_tf.py`.

- [ ] **Step 1 (test first, abs_eval + prune):**

```python
# tests/fla/test_tf.py
from deffai.fla import tf
from deffai.fla.abs_memory import AbstractMemory as Mem
from deffai.fla.abs_value import AbsInt, IntSet
from deffai.ir.expr import ConstInt
from deffai.ir.type_ import Integer
def test_abs_eval_constint():
    assert tf.abs_eval(ConstInt(Integer(32), 9), Mem.empty()) == AbsInt(IntSet({9}))
```

- [ ] **Step 2:** Run; FAIL.
- [ ] **Step 3:** Implement `tf.py`: `abs_eval(expr, mem)`, `prune`/`nprune`
  (constrain a variable using a metadata predicate after a true/false branch),
  and `transfer(bb, mem)` (apply each stmt's effect, dispatching on `Inst`
  variant: BinaryOp→`binop`, ICmp→`compop`, Load/Store via `env` aliasing,
  Prune/NPrune→`prune`/`nprune`, etc.). Faithful to `tF.ml` + `abstractSemantics.ml`.
- [ ] **Step 4:** Tests: `prune` narrows an `IntSet` against an `eq` predicate;
  `transfer` over a 2-stmt block produces the expected memory.
- [ ] **Step 5:** Run `pytest tests/fla -q`; PASS.
- [ ] **Step 6:** Commit: `feat(fla): port transfer function`.

---

## Task 8: Analyzer framework — `context`, `graph`, `states`, `icfg`, `llvm_analyzer`

Ports `analyzer/context.ml` (ABC, implemented by `flactxt`), `graph.ml` (ABC),
`states.ml`, `icfg.ml`, `llvmAnalyzer.ml`. Functors collapse to concrete classes
bound to `flactxt`/`abs_memory`/`tf`. `summary` is a module-level global.

**Files:** Create those 5 modules; Test `tests/analyzer/test_states.py`, `test_llvm_analyzer.py`.

- [ ] **Step 1 (test first, states nested map):**

```python
# tests/analyzer/test_states.py
from deffai.analyzer import states
from deffai.fla import flactxt
from deffai.fla.abs_memory import AbstractMemory as Mem
def test_update_find():
    s = states.empty()
    c = flactxt.empty()
    s = states.update(("bbA", c), Mem.empty(), s)
    assert states.find_mem(("bbA", c), s) == Mem.empty()
```

- [ ] **Step 2:** Run; FAIL.
- [ ] **Step 3:** Implement `states.py`: nested `bb → ctxt → memory` dict with
  `empty/mem/mem'/find/find_mem/find_mem_option/update/iter/fold'/pp` and a
  `No_state` exception (faithful to `states.ml`); `context.py`/`graph.py` ABCs.
- [ ] **Step 4:** Implement `icfg.py`: `make`, `succ`, `next_intra`,
  `preds_intra`, `next_fallback`, `next` (concrete over `abs_memory`+`flactxt`),
  faithful to `icfg.ml`.
- [ ] **Step 5:** Implement `llvm_analyzer.py`: `LoopCounter` (per-(bb,ctxt) count,
  `set_max_count`), `init(module)`, `analyze(entry, init_states)` — worklist
  fixpoint joining predecessors, widening when `LoopCounter` exceeds max, using
  `icfg.next_intra`; module-level `summary`, `llmodule`, `icfg` globals + `reset()`.
  **Porting note:** the OCaml `!=` change-test (≈ line 248) becomes a value
  inequality / `not le && not >=` check — verify against the OCaml semantics when
  writing it; add a comment citing `llvmAnalyzer.ml`.
- [ ] **Step 6:** Test `llvm_analyzer` on a tiny hand-built `Module` (2-block loop)
  asserting the fixpoint terminates and the summary memory is as expected.
- [ ] **Step 7:** Run `pytest tests/analyzer -q`; PASS.
- [ ] **Step 8:** Commit: `feat(analyzer): port states/icfg/llvm_analyzer`.

---

## Task 9: CCM + CTG — `ccm`, `ctg`

Ports `transformer/ccm.ml` and `ctg.ml`. Functors collapse to concrete classes
over `abs_memory`/`states`. `pool`/`ccm_`/`ctg`/`contexts` are module globals.

**Files:** Create `deffai/fla/ccm.py`, `ctg.py`; Test `tests/fla/test_ccm.py`, `test_ctg.py`.

- [ ] **Step 1 (test first):** build a small `Summary` (states) with two contexts
  by hand and assert `ccm.get_ctxts(func, summary)` returns both, and
  `ctg` records the transition between them. (Construct minimal `states` directly;
  no analyzer run needed.)
- [ ] **Step 2:** Run; FAIL.
- [ ] **Step 3:** Implement `ccm.py`: `get_ctxts`, `find_bb_with_ctxt` (builds the
  per-context sub-CFG into `ccm_`), `find'`, `pp'`; module globals `pool`, `ccm_`
  + `reset()`. Faithful to `ccm.ml`.
- [ ] **Step 4:** Implement `ctg.py`: `CtxtSet`/`CTG` (dict keyed by `FlaCtxt`),
  `get_ctxts`, `make_ctg`, `find`/`find_opt`, `pp`; globals `ctg`, `contexts`
  + `reset()`. Faithful to `ctg.ml`.
- [ ] **Step 5:** Run `pytest tests/fla -q`; PASS.
- [ ] **Step 6:** Commit: `feat(fla): port ccm/ctg`.

---

## Task 10: LLVM read shim + lifter — `llvm_read`, `util`, `transform`

**The riskiest task.** Ports `src/util/util.ml` and `src/transform/transform.ml`.
This is the only Phase-1 code that touches LLVM. Requires llvmlite.

**Files:** Create `deffai/llvm_read.py`, `deffai/util/util.py`, `deffai/transform/transform.py`;
Test `tests/transform/test_transform.py` (fixtures: hand-written `.ll` snippets).

- [ ] **Step 1:** Install llvmlite in the venv and record its LLVM version.

```bash
. .venv/bin/activate
python -m pip install llvmlite
python -c "import llvmlite.binding as b; print(b.llvm_version_info)"
```
Expected: prints a version tuple, e.g. `(15, 0, 0)`. **Record it** in
`README_port.md` — golden outputs must be generated with an OCaml LLVM of the
same major version.

- [ ] **Step 2 (test first, lift a tiny function):**

```python
# tests/transform/test_transform.py
import llvmlite.binding as llvm
from deffai.transform.transform import transform_module
LL = '''
define i32 @f(i32 %a) {
entry:
  %c = add i32 %a, 1
  ret i32 %c
}
'''
def setup_module(_):
    llvm.initialize(); llvm.initialize_native_target(); llvm.initialize_native_asmprinter()
def test_lift_one_block():
    mod = transform_module(llvm.parse_assembly(LL))
    f = mod.function_map["f"]
    assert f.entry == "entry"
    bb = f  # entry block present in bbpool
```

- [ ] **Step 3:** Run; FAIL.
- [ ] **Step 4:** Implement `llvm_read.py`: a thin shim exposing exactly the read
  ops the OCaml uses — `value_text(v) = str(v)`, `opcode(v)`, `operands(v)`,
  `type_of(v)`, `classify_value(v)`, `icmp_predicate(v)`, type queries
  (`integer_bitwidth`, `element_type`, `vector_size`, `array_length`), block/inst
  iteration, `value_name`. Where llvmlite lacks a structured accessor, parse
  `str(v)` (the OCaml already does this). All llvmlite quirks live here.
- [ ] **Step 5:** Implement `util.py`: port `util.ml`'s regex helpers
  (`get_name`, `get_bbname`, `get_llbb_name`, `get_vec_*`, `get_array_list`,
  `get_type` string→`Type`, `get_int` →`int`, `get_float`, `get_fname*`,
  `is_global`) operating on `value_text`. Keep the regexes identical to `util.ml`.
- [ ] **Step 6:** Implement `transform.py`: `transform_cond`, `transform_lltype`,
  `transform_expr_type`, `transform_e`, and `transform_module` (iterate functions
  → blocks → instructions, build `Inst`/`Term`/`Stmt`/`Basicblock` into `bbpool`,
  build each `Function.cfg`, assemble `Module`). Faithful to `transform.ml`.
  Populate `bbpool.pool` as a side effect, like the OCaml.
- [ ] **Step 7:** Run `pytest tests/transform -q`; PASS. Add fixtures with `switch`,
  `icmp`, `getelementptr`, `select`, vector/array constants to exercise the
  parser paths; assert the lifted `Inst`/`Term` shapes.
- [ ] **Step 8:** Commit: `feat(transform): port llvm_read shim + util + lifter`.

---

## Task 11: AST passes — `transform2`, `transform3`, `transform4`, `transform_meta`, `transform_select`

Ports the five AST→AST passes. Pure AST manipulation that mutates `bbpool`. No LLVM.

**Files:** Create those 5 modules under `deffai/transform/`; Test one test module each under `tests/transform/`.

- [ ] **Step 1 (test first, per pass):** for each pass, build a small lifted
  `Function`/`bbpool` by hand and assert the post-pass CFG/stmts. E.g. for
  `transform3` (prune insertion): a function with one `CondBr` gains
  `#prune_true`/`#prune_false` blocks with `Prune`/`NPrune` stmts and rewired CFG
  edges. For `transform4`: stmts unrelated to the switch state var are removed.
- [ ] **Step 2:** Run; FAIL.
- [ ] **Step 3:** Implement each pass faithful to its OCaml file:
  - `transform2.py` — split `Call` into `CallSite`+`ReturnSite`, new BBs in `bbpool`, update CFG (`transform2.ml`).
  - `transform3.py` — insert `Prune`/`NPrune` after `CondBr`/`Switch`, new `#prune_*` BBs (`transform3.ml`).
  - `transform4.py` — `add_ctxt_var` finds switch-cond vars; `collect_fla_vars` fixpoint over a module-level set; `prune_unused_stmts` removes non-FLA stmts (`transform4.ml`).
  - `transform_meta.py` — `calc_alias`/`make_alias` build the `Metadata` alias map (`transform_meta.ml`).
  - `transform_select.py` — replace `Select` with alloca+cond-store+load and new BBs (`transform_select.ml`).
- [ ] **Step 4:** Run `pytest tests/transform -q`; PASS.
- [ ] **Step 5:** Commit: `feat(transform): port transform2/3/4/meta/select`.

---

## Task 12: Output — `pp`, `dot`, `to_dot`, CFG/JSON export

Ports `util/pp.ml`, `dot.ml`, `to_dot.ml`; adds a JSON exporter for the recovered
control flow (the IDA-useful artifact).

**Files:** Create `deffai/util/pp.py`, `dot.py`, `to_dot.py`, `deffai/fla/export.py`;
Test `tests/util/test_dot.py`, `tests/fla/test_export.py`.

- [ ] **Step 1 (test first):** `dot` AST renders a 2-node graph to the expected
  DOT string; `export.recovered_cfg_json(ccm_, ctg)` returns
  `{"contexts":[...], "edges":[...], "subcfgs":{...}}` for a hand-built CCM/CTG.
- [ ] **Step 2:** Run; FAIL.
- [ ] **Step 3:** Implement `pp.py` (ANSI color printf), `dot.py` (DOT AST + `pp`),
  `to_dot.py` (`bb_to_node`/`cfg_to_dot`/`func_to_dot`/`make`) faithful to OCaml;
  `export.py` serializing CCM (`ccm_`) and CTG (`ctg`) to dot + JSON.
- [ ] **Step 4:** Run `pytest -q`; PASS.
- [ ] **Step 5:** Commit: `feat(util): port dot/to_dot + recovered-CFG export`.

---

## Task 13: Orchestration + CLI — `fla_analyzer`, `__main__`

Ports `transformer/fla_analyzer.ml` (orchestration) and the analysis portion of
`transformer.ml`'s `main` (arg parsing). Wires Phase 1 end-to-end.

**Files:** Create `deffai/fla/fla_analyzer.py`, `deffai/__main__.py`; Test `tests/test_pipeline.py`.

- [ ] **Step 1 (test first, end-to-end on a tiny flattened `.ll`):** parse a small
  hand-written flattened function, run `fla_analyzer.analyze(...)`, assert the
  recovered CTG has the expected transitions and CCM has the expected per-context
  sub-CFGs.
- [ ] **Step 2:** Run; FAIL.
- [ ] **Step 3:** Implement `fla_analyzer.py`: `init(state_var)` (Init pipeline:
  lift → keep no_prune copy → `transform_prune`(=transform3) → `transform_fla`
  (=transform4) → make_llm → make_call_graph), then `analyze()` (set
  `flactxt.size`=k, `LoopCounter.set_max_count`=threshold, run analyzer from
  entry, build CCM+CTG). Faithful to `fla_analyzer.ml` (already read). Reset all
  module globals at entry.
- [ ] **Step 4:** Implement `__main__.py`: CLI
  `deffai <in.bc> <target_func> <k> <loop_threshold> <out> <state_var>`; for
  Phase 1, `<out>` receives the recovered CFG (dot + JSON) and CCM/CTG dumps to
  stdout (the `.ll` rebuild is Phase 2).
- [ ] **Step 5:** Run `pytest -q` (full suite); PASS.
- [ ] **Step 6:** Commit: `feat: Phase 1 end-to-end CFG recovery + CLI`.

---

## Task 14: Golden-output harness

Sets up the OCaml-vs-Python comparison once a `.bc` sample + OCaml build exist.

**Files:** Create `tests/golden/conftest.py`, `tests/golden/test_golden.py`, `tests/golden/README.md`.

- [ ] **Step 1:** Document in `tests/golden/README.md` how to build the OCaml
  (`opam install . && dune build`) and run it to capture golden CCM/CTG dumps and
  (later) `.ll`, on a machine with the matching LLVM major version.
- [ ] **Step 2:** Implement `test_golden.py`: parametrized over sample `.bc` files
  in `tests/golden/samples/`; run the Python pipeline, normalize ordering (sort
  CCM/CTG lines — OCaml `Map`/`Set` order vs Python differ), and assert equality
  against `*.ccm.golden`/`*.ctg.golden`. Skip with a clear message if samples or
  goldens are absent.
- [ ] **Step 3:** Run `pytest tests/golden -q`. Expected: skipped (no samples yet)
  or PASS (once user supplies samples + goldens).
- [ ] **Step 4:** Commit: `test: golden-output harness for OCaml parity`.

---

## Self-review notes (completed)

- **Spec coverage:** every spec section maps to a task — IR layer (Tasks 1–3),
  domains/memory (4–5), flactxt hashable type (6), tf (7), analyzer framework (8),
  CCM/CTG (9), lifter+llvm_read shim (10), AST passes (11), output/dot/JSON (12),
  orchestration/CLI (13), golden harness (14). Dead code (`wto_analyzer`,
  `weak_topological_order`, `call_site_context`, `opt`, `ccm_backup`) intentionally
  omitted per spec non-goals. Phase 2 (rebuild/`.ll`) intentionally out of this plan.
- **Placeholder scan:** none — every task names exact OCaml source + Python target
  + tests + commands.
- **Type consistency:** `FlaCtxt` (Task 6) is the key type used by `states`
  (8), `ccm`/`ctg` (9); `AbstractMemory` (5) used by `tf` (7), analyzer (8);
  `bbpool.pool` populated by lifter (10) and read everywhere — consistent.
- **Known external risks (from spec):** llvmlite/LLVM version must match the OCaml
  toolchain (Task 10 Step 1 records it); golden outputs need the OCaml built
  elsewhere (Task 14).
```
