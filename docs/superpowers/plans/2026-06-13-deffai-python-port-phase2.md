# DeFFai Python Port — Phase 2 (Rebuild) Plan

> Execute subagent-driven. Reference: the design spec
> `docs/superpowers/specs/2026-06-13-deffai-python-port-phase2-design.md` and the
> OCaml source `transformer/transformer.ml` (lines 115–668). Faithful port.

**Goal:** reconstruct the de-flattened function with `llvmlite.ir` from CCM/CTG and
emit verified `.ll`.

**Package:** new module `deffai/rebuild/` with focused files; wired into
`deffai/__main__.py` (Phase 2 path emits `.ll` instead of JSON when the output
ends in `.ll`).

```
deffai/rebuild/__init__.py
deffai/rebuild/origfn.py     # P2.1 read original fn (blocks, instrs, ssa-name->def, value_kind)
deffai/rebuild/ir_emit.py    # P2.2 TypeRef->ir.Type + opcode->IRBuilder transpile
deffai/rebuild/state.py      # shared module-level rebuild state + reset()
deffai/rebuild/build.py      # P2.3 add_block, P2.4 dataflow, P2.5 set_use, P2.6 terms, P2.7 driver
```

State lives in `state.py` (module-level dicts, `reset()`), keyed per the spec.

---

## P2.1 — `origfn.py`: original-function reader

**Interface:**
- `OrigInstr` dataclass: `id:int, opcode:str, name:str|None, type, operands:list, text:str, raw` (raw = llvmlite ValueRef).
- `OrigBlock`: `loc:str (block name), instrs:list[OrigInstr], terminator:OrigInstr`.
- `read_function(func_ref) -> OrigFn` with: `blocks_by_loc: dict[str, OrigBlock]`,
  `def_by_name: dict[str, OrigInstr]` (SSA result name → defining instr),
  `args: list`, `name`, `return_type`.
- `classify_operand(op) -> ("instr"|"arg"|"const"|"block"|"global", key)` using
  `value_kind` + SSA name.

**Test:** read the flattened sample fn; assert blocks_by_loc has the dispatcher
block, its terminator opcode is `switch`, and `def_by_name` resolves a known `%`.

## P2.2 — `ir_emit.py`: type + instruction reconstruction

**Interface:**
- `to_ir_type(TypeRef) -> ir.Type` (iN, ptr(opaque), void, float/double, array, vector).
- `emit_instr(builder, orig: OrigInstr, resolve) -> ir.Value|None` where
  `resolve(operand) -> ir.Value` maps an original operand to its new value.
  Dispatch opcode → IRBuilder method (add/sub/mul/sdiv/udiv/srem/urem/shl/lshr/
  ashr/and_/or_/xor/icmp_signed/icmp_unsigned/load/store/gep/zext/sext/trunc/
  select/call). Unhandled → return a typed `undef` and `log()` it (no crash).
- `const_of(orig_operand) -> ir.Constant` for ConstantInt etc.

**Test:** build a 1-block ir.Function, emit `add`/`icmp`/`zext` from parsed
originals with a stub resolve; assert `str()` contains the expected ops and the
module verifies.

## P2.3–P2.7 — `build.py`

Port, in order, each as its own function with the spec's data structures:
- `add_block(ctxt, bb)` — graph + clone slots + `gen`/`all_defs` + `pred`/`next`.
- `make_gen_kill`, `make_in_out_fixpoint` — reaching defs.
- `set_use` — operand fixing + PHI insertion (`find_phi_loc`, `add_incoming`).
- `collect_condition`, `set_terms` — terminator rewiring.
- `rebuild(target_name, k, threshold, state_var, llvm_module) -> str` driver:
  runs Phase-1 analysis (`fla_analyzer.analyze`), then the above, emits
  `str(module)`, re-parses + `verify()`, returns the `.ll` text.

**Tests (P2.8):** on the flattened sample —
- `rebuild(...)` returns `.ll` that `llvm.parse_assembly(...).verify()` accepts;
- the de-flattened function has **no `switch` on the state variable**;
- real edges exist (e.g. a block branching to the block that was case-1's body);
- idempotent across two runs.

## CLI wiring

`deffai/__main__.py`: if `<out>` ends with `.ll`, call `rebuild(...)` and write
the `.ll`; else keep the Phase-1 JSON/CCM/CTG behavior. Document both.

## Risks / notes
- llvmlite `ir` post-hoc operand mutation is awkward → emit with resolved
  operands (defs dominate uses) + deferred PHI `add_incoming`.
- The OCaml `set_use` loops operands `0..num_operands` inclusive (likely a bug);
  the port iterates valid indices and treats `switch` as 1 operand (the cond).
  Record in docs/port-notes.md.
- No golden parity here (needs OCaml + matching LLVM); validate via parse+verify+
  structural checks.
