# DeFFai Python Port — Phase 2 (Rebuild) Design

**Date:** 2026-06-13
**Status:** Design → implementation (subagent-driven)
**Depends on:** Phase 1 (PR #1) — CCM/CTG recovery.

## Goal

Reproduce the OCaml `transformer.ml` rebuild: turn the recovered CCM/CTG into a
**de-flattened LLVM function** and emit it as `.ll`. This is DeFFai's actual
product (the `<.ll output>` CLI argument).

## Mechanism

llvmlite cannot clone/mutate a parsed module, so the de-flattened function is
**reconstructed fresh** with `llvmlite.ir`:

- Build a new `ir.Module` + `ir.Function` with the target's signature.
- One new `ir.Block` per `(context, bb_name)` reached by the traversal (a real
  block duplicated across contexts ⇒ multiple copies).
- Emit each original instruction into its new block via `ir.IRBuilder`, resolving
  operands through a value map; PHIs via `add_incoming` (deferred).
- Output is verifiable: re-parse with `llvmlite.binding` + `verify()`.

Original-value identity uses the **SSA name** (unique per function): read the
original function once, index instructions, and map operand → defining
instruction by name. Constants/globals/args/blocks are recognised by `value_kind`.

## Inputs (from Phase 1, in-memory)

- The original llvmlite `ModuleRef` (read-only) + target `FunctionRef`.
- `ccm.ccm_`: `dict[FlaCtxt, dict[bb_loc, [succ_loc]]]` — per-context sub-CFG,
  keyed by **LLVM block names** (the `loc` field).
- `ctg.ctg`: `dict[FlaCtxt, set[FlaCtxt]]` — context transitions.
- `flactxt.pp(ctxt)` — the context label string used to name new blocks
  (`ctxt_str + bb_name`), matching the OCaml.

Note the CCM/CTG sub-CFGs are over LLVM block names (`loc`); the rebuild maps
those back to the original llvmlite blocks by name.

## Algorithm (faithful to transformer.ml)

State (module-level dicts, keyed by `(ctxt, bb_name)` unless noted):
`bbname` `(ctxt,bb)→ir.Block`, `next`/`pred` edge sets, `gen`, `kill`, `in`,
`out` (sets of *clone ids*), `newI` `(ctxt,bb,orig_id)→new ir.Value`,
`origI` `new→orig_id`, `all_defs` `orig_id→set[clone keys]`, `condition`
`ctxt→orig terminator`.

1. **add_block(ctxt, bb_name)** [recursive, visited-guarded]
   - Create `ir.Block` named `pp(ctxt)+bb_name`; record in `bbname`.
   - `clone_bb`: for each original instruction, register a clone slot
     `newI[(ctxt,bb,orig_id)]`, collect value-producing instrs into `gen[(ctxt,bb)]`
     and accumulate `all_defs[orig_id]`.
   - Successors by the **original** terminator:
     - `switch` → for each `ctxt' ∈ CTG[ctxt]`: `entry' = Cfg.entry(CCM[ctxt'])`;
       edge `(ctxt,bb)→(ctxt',entry')`; recurse.
     - `ret`/`unreachable` → no successors.
     - else → `succs = CCM[ctxt][bb_name]`; edge `(ctxt,bb)→(ctxt,succ)`; recurse.
2. **gen/kill**: `kill[(ctxt,bb)] = ∪_{i∈gen} (all_defs[orig(i)] \ {i})`.
3. **in/out fixpoint**: `in = ∪ out[preds]`, `out = gen ∪ (in \ kill)`, iterate
   until stable (a `changed` flag, like the OCaml `flag`).
4. **set_use**: per new block, per cloned instruction, per operand —
   - local def earlier in same block (incl. `alloca`) → use it;
   - else `defs = all_defs[operand] ∩ in[(ctxt,bb)]`: 0 → leave; 1 → use it;
     >1 → if constant/block operand leave, else build a PHI at `find_phi_loc`
     (walk up single-pred chain) with one incoming per def, matched to the pred
     whose `out` contains that def.
5. **collect_condition**: walking CTG, for each context's exit block whose
   original terminator is `switch`/conditional-`br`, stash the condition.
6. **set_terms**: per context, per sub-CFG block, set the new terminator by
   sub-CFG out-degree — 0 (`ret` stays; `switch` → 1:`br`, 2:`icmp eq`+`cond_br`
   on the next-context case value, n:`switch` with a case per next context),
   1 → `br`, 2 → `cond_br` on the (cloned) condition.
7. Emit `str(ir.Module)`; parse+verify; write `.ll`.

## Reconstruction details (`llvmlite.ir`)

- **Types**: `TypeRef → ir.Type` (`i N` → `ir.IntType(N)`, `ptr` → `ir.PointerType()`
  opaque (or `i8*` if typed), `void`, `float`/`double`, `[N x T]`, `<N x T>`).
- **Instruction transpile**: dispatch on `opcode` to the matching `IRBuilder`
  call (`add`/`sub`/.../`icmp_signed`/`icmp_unsigned`/`load`/`store`/`gep`/
  `zext`/`sext`/`trunc`/`select`/`call`/`phi`). Operands resolved by the value
  map; constants rebuilt as `ir.Constant`. Unhandled opcodes: emit a typed
  `undef`/passthrough and log (no silent corruption).
- **Emit order**: emit blocks so non-PHI operands are already mapped (defs
  dominate uses); PHIs created empty then `add_incoming` in a second pass.

## Out of scope / non-goals

- Byte-identical output vs the OCaml (needs matching LLVM + golden samples).
- Instructions never produced by OLLVM-flattened integer code (vector shuffles,
  aggregates) beyond a safe passthrough.

## Validation

- Constructed flattened `.ll` samples: assert the rebuilt module **parses** and
  **`verify()`s**, the dispatcher `switch` on the state variable is **gone**, and
  real control-flow edges are present.
- Golden parity deferred to the Phase-1 harness once `.bc` samples + OCaml output
  exist.
