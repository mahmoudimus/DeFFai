# DeFFai → Python Port — Design

**Date:** 2026-06-12
**Status:** Design (pending user review)

## Goal

Produce a faithful Python port of DeFFai — a control-flow-flattening (CFF)
deobfuscator that uses abstract interpretation over LLVM IR to recover a
dispatcher's real control flow and rebuild a de-flattened function. The port
runs **standalone on `.bc`/`.ll` files** (it does not run inside IDA; "for IDA"
means the user feeds it IR and uses the recovered control flow / de-flattened
output in their reversing workflow).

## Locked decisions

1. **Approach A — structure-preserving port.** Mirror the OCaml file/module
   layout 1:1 as Python modules. Each OCaml functor is instantiated exactly once
   in the program, so port the *concrete instantiated* class directly rather than
   reproducing OCaml's generic functor machinery. Lowest semantic-drift risk and
   easy to diff against the OCaml.
2. **LLVM binding: `llvmlite` + workaround.** The analysis/lifting layer is
   read-only LLVM (llvmlite reads it fine; the OCaml already works textually via
   `string_of_llvalue`, which maps onto `str(llvmlite ValueRef)`). The rebuild
   layer cannot mutate the parsed module, so it reconstructs the de-flattened
   function fresh.
3. **Full pipeline, phased.** Phase 1 = lift → analyze → recover CCM/CTG/CFG
   (usable milestone). Phase 2 = reaching-defs / SSA reconstruction → emit the
   de-flattened `.ll`.
4. **Validation: golden output from the OCaml.** Build/run the original OCaml on
   sample `.bc` files to produce golden CCM/CTG/`.ll`, then assert the Python
   port matches.

## What the tool does (pipeline)

CLI (matches the OCaml usage):
`deffai <in.bc> <target_func> <k> <loop_count_threshold> <out.ll> <state_var>`

1. **Lift** the LLVM module into the project's own IR/AST (`src/ir`), via
   `transform.transform_module`. Keep an un-pruned copy of the AST
   (`module_no_prune` / `bbpool_no_prune`) for the rebuild phase.
2. **AST passes:** split calls (`transform2`), insert prune/nprune constraint
   nodes after conditional/switch branches (`transform3`), prune statements
   unrelated to the FLA state variable (`transform4`), build metadata aliases
   (`transform_meta`), eliminate `select` (`transform_select`).
3. **Abstract interpretation** (`LlvmAnalyzer` fixpoint) over the AST using the
   FLA product domain (`abs_value`: integer-set × address-set) and the FLA
   context `flactxt` (bounded list of `bb_name → switch-case` maps; depth = `k`).
   Loop iterations capped by `loop_count_threshold` with widening.
4. **CCM** (Context-Call Map): per recovered context, the sub-CFG of real basic
   blocks. **CTG** (Context Transition Graph): which contexts can follow which.
5. **Rebuild** (Phase 2): clone the real blocks per context, reconnect real
   control flow from CTG, recompute SSA via a reaching-definitions dataflow
   (gen/kill/in/out fixpoint) inserting PHIs where defs converge, rewrite
   terminators (`br`/`switch`), delete original blocks, emit `.ll`.

## Package layout

```
deffai/
  ir/          ← src/ir/      type, op, cond, expr, stmt, term, inst,
                              metadata, global_, basicblock, bbpool, cfg, function_, module_
  util/        ← src/util/    util (llvm read helpers), pp, dot, to_dot
  transform/   ← src/transform/  transform (LLVM→AST lift), transform2/3/4,
                              transform_meta, transform_select
  analyzer/    ← src/analyzer/   abstract_domain, abstract_memory, context, env,
                              graph, states, icfg, llvm_analyzer
  fla/         ← transformer/  abs_addr, abs_value, abs_memory, tf, flactxt, ccm, ctg, fla_analyzer
  llvm_read.py shim isolating all llvmlite read quirks + regex parsing
  rebuild.py   ← transformer/transformer.ml   (Phase 2)
  __main__.py  CLI entry point
```

(Module names ending in `_` avoid shadowing Python builtins/keywords:
`global_`, `function_`, `module_`, `type_` if needed.)

## Module mapping (OCaml → Python) and LOC

### IR layer (`src/ir/` → `deffai/ir/`) — pure data, low risk
- `type.ml` (39) → `type_.py` — type lattice (Integer/Float/Pointer/Vector/Array/Label/Void/Double/Undef), `get_bitwidth`, `get_size`.
- `op.ml` (29), `cond.ml` (18) → enums.
- `expr.ml` (50) → `Expr` (ConstInt with Python `int`, ConstFP, Name{ty,name}, Vector, Array, Void, Undef), `typed_var_of_expr`, `get_type`.
- `stmt.ml` (22), `term.ml` (33), `inst.ml` (58) → instruction/terminator dataclasses.
- `metadata.ml` (37) → alias map (Pointer | Predicate{cond,op0,op1}).
- `global.ml` (1), `basicblock.ml` (20), `function.ml` (7), `module.ml` (51) → data wrappers.
- `bbpool.ml` (25) → **module-level mutable `pool` dict** (the central global).
- `cfg.ml` (90) → adjacency-list CFG; `visit`/`visit'` become module-level sets.

### Util (`src/util/` → `deffai/util/`)
- `util.ml` (70) → regex parsing of `str(ValueRef)`; `Z.t` → Python `int`. Pairs with `llvm_read.py`.
- `pp.ml` (15), `dot.ml` (83), `to_dot.ml` (64) → output helpers (CCM/CTG dumps, dot).

### Transform / lifting (`src/transform/` → `deffai/transform/`)
- `transform.ml` (~200+, partially read) → **the lifter; riskiest module.** Mixes
  structured LLVM queries (`classify_value`, `classify_type`, `integer_bitwidth`,
  `element_type`, `vector_size`, `array_length`, `type_of`, `operand`,
  `icmp_predicate`) with text parsing. Behind `llvm_read.py`.
- `transform2.ml` (131) call-splitting, `transform3.ml` (88) prune insertion,
  `transform4.ml` (156) FLA-var pruning (fixpoint over a mutable set),
  `transform_meta.ml` (30), `transform_select.ml` (60+). All mutate `bbpool`.

### Analyzer framework (`src/analyzer/` → `deffai/analyzer/`)
- `abstract_domain.ml` (21) → ABC documenting the domain interface.
- `abstract_memory.ml` (122) `Make(AbsVal)` → concrete `AbstractMemory` over `abs_value`.
- `context.ml` (25) → ABC (implemented by `flactxt`).
- `env.ml` (18) → module-level mutable `env`.
- `graph.ml` (7) → ABC.
- `states.ml` (118) `Make(Ctxt)(AbsMem)` → nested `bb → ctxt → memory` map; `No_state` exception.
- `icfg.ml` (97) `Make(AbsMem)(Ctxt)` → concrete ICFG; analyzer uses `next_intra`.
- `llvm_analyzer.ml` (310) `Make(5 params)` → **the fixpoint loop.** Note the
  `!=` physical-equality check (line ~248) — translate as a value/`<=` change
  test, verified during implementation. `LoopCounter` caps iterations + widening.

### FLA layer (`transformer/` → `deffai/fla/`)
- `abs_addr.ml` (54) address-set domain.
- `abs_value.ml` (492) → **largest single module**: product of address-set and
  integer-set (with `CompOp`/`BinOp` submodules); `Z.t` → `int`. Lattice +
  `alpha`/`binop`/`compop` transfer.
- `abs_memory.ml` (3) → `AbstractMemory` instantiated with `abs_value`.
- `tf.ml` (100+) → transfer function: `abs_eval`, `prune`/`nprune` constraint
  propagation off metadata predicates.
- `flactxt.ml` (`flaCtxt2.ml`, 174, already read) → **must be an immutable,
  hashable value type** (list of `str→Cond/Empty` maps) with structural
  `__eq__`/`__hash__`: CCM, CTG, States, and rebuild all key on it. `push_back`
  bounded by `size` (= `k`). `apply` derives successor contexts from the switch's
  abstract value.
- `ccm.ml` (100) `Make(AbsMem)(Summary)` → builds context→sub-CFG map; mutable
  `pool`/`ccm'` globals.
- `ctg.ml` (100+) `Make(Summary)` → builds context-transition graph; mutable
  `ctg`/`contexts` globals.
- `fla_analyzer.ml` (54, already read) → orchestration: `init` → analyze → CCM/CTG.

### Rebuild (`transformer/transformer.ml`, 672, already read → `deffai/rebuild.py`) — Phase 2
Reaching-defs dataflow (`clone_bb`/`make_gen_kill`/`make_in_out_fixpoint`),
SSA/PHI reconstruction (`set_use`, `find_phi_loc`), terminator rewiring
(`collect_condition`, `set_terms` — emits `br`/`icmp`+`cond br`/`switch`+`add_case`),
then emit `.ll`. **All LLVM mutation lives here.**

## OCaml-ism translation strategy

| OCaml | Python |
|---|---|
| Functors instantiated once | Concrete classes; keep domain interface as an ABC for legibility only |
| `ref` globals (`bbpool.pool`, `env`, `cfg.visit`, `ccm'`, `ctg`, `flactxt.size/fname/current/label`, analyzer `summary`) | Module-level mutable state, 1:1 with OCaml |
| `Z.t` (zarith) | native Python `int` |
| `Set.Make`/`Map.Make` with structural compare | `set`/`dict`; structured keys (esp. `FlaCtxt`) become frozen, hashable value types with structural `__eq__`/`__hash__` |
| `Obj.magic`/`==` pointer-identity maps over `llvalue` (rebuild only) | Sidestepped: rebuild drives off our own AST nodes / a single-pass stable index with natural identity |
| `Format` printers | `pp()`/`__str__` to a stream — needed for CCM/CTG/dot parity |
| `failwith`, `No_state`, `No_Called` | exceptions |
| `Util.ml` regex over `string_of_llvalue` | same regex over `str(ValueRef)`, isolated in `llvm_read.py` |

## Phasing & milestones

**Phase 1 — Analysis (milestone: recover de-flattened control flow):**
1. `ir/` data types + `bbpool`/`cfg`/`function`/`module`.
2. `llvm_read` shim + `util` + `transform` lifter (LLVM-read boundary; riskiest).
3. `transform2/3/4/meta/select`.
4. `analyzer/` framework + `LlvmAnalyzer`.
5. `fla/` domain (`abs_addr`, `abs_value`, `abs_memory`, `tf`, `flactxt`).
6. `ccm` + `ctg` + `fla_analyzer`.
7. Output: CCM/CTG text dumps (parity with OCaml `pp`) + recovered CFG as dot/JSON.

**Phase 2 — Rebuild & emit `.ll`:** the reaching-defs/SSA reconstruction and
emission. **Key tension, finalized at Phase 2 kickoff:** the OCaml clones real,
lossless LLVM instructions; under llvmlite we reconstruct from either (a) our
lifted AST (stable identity, but lifter is lossy — unhandled ops become `Other`)
or (b) llvmlite-read original instructions (lossless, but needs an
opcode→`ir.IRBuilder` reconstruction map + single-pass stable index for
identity). Leaning toward (b) with `llvmlite.ir`, verifying the result parses.
Decision deferred until Phase 1 proves lifter coverage on real inputs.

## Validation strategy

Golden-output from the OCaml: build the OCaml (`opam install . && dune build`),
run on sample `.bc`, capture CCM/CTG dumps (`CCM.pp'`/`CTG.pp`) and the emitted
`.ll`. Python port asserts byte/structural equality (normalizing nondeterministic
ordering — OCaml `Map`/`Set` iteration order vs Python — by sorting before
compare). Build small synthetic IR unit tests for the lifter and abstract domain
in parallel.

## Prerequisites & environment risks

- **No sample `.bc`/`.ll` in repo** — user provides obfuscated samples.
- **No OCaml toolchain on the dev machine** (opam/dune/ocaml/LLVM OCaml bindings
  absent) — must be set up wherever golden outputs are generated. User owns this.
- **llvmlite not installed; machine Python is 3.14** — llvmlite wheels typically
  lag new CPython releases. Plan: a pinned 3.11–3.13 virtualenv with an llvmlite
  whose bundled LLVM version matches the OCaml toolchain's LLVM (so textual IR and
  parsing line up). Confirm LLVM version parity early.

## Non-goals / out of scope

- Running inside IDA (IDAPython) — explicitly not this port.
- Operating on native disassembly or Hex-Rays microcode.
- Porting confirmed-dead code: `wto_analyzer`, `weak_topological_order` (used
  only by `wto_analyzer`), `call_site_context`, `opt`, `ccm_backup`, and
  interprocedural `call_graph` paths if unreferenced on the FLA path. Each is
  confirmed unreferenced before being dropped; if `llvm_analyzer` turns out to
  need `weak_topological_order`, it gets ported.
- Performance optimization beyond matching the OCaml's behavior.
