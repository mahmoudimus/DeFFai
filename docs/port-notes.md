# Port notes — deliberate deviations from the OCaml

Tracked so faithful-output (golden) comparison in Task 14 is informed. Most are
OCaml `pp` functions that take a `Format.formatter` but call `Format.printf`
(stdout) for part of their output — almost certainly oversights that produce
interleaved stdout text. The Python port instead returns the full text in the
`pp` return value (clean, no stray stdout).

| OCaml site | OCaml behavior | Python port |
|---|---|---|
| `inst.ml` `pp (Call …)` | `Format.printf "call %s"` → stdout; contributes nothing to the formatter | `inst.pp(Call)` returns `"call <name>"` |
| `metadata.ml` `Alias.pp` | `Format.printf "alias : "` → stdout, then entries to formatter | header included in returned string |
| `cfg.ml` `pp` | per-line `"\n"` via `Format.printf` → stdout | `"\n"` included in returned string |

If a golden artifact turns out to depend on the exact stdout interleaving, revisit
these in Task 14.

## Dead code skipped (confirmed unreferenced on the FLA path)

`fla_analyzer.init` only runs `transform_prune` (transform3) and `transform_fla`
(transform4). These are **not** ported (commented out / unused on the FLA path):
`transform2` (call splitting), `transform_select`, `callGraph` (the analyzer uses
`Icfg.next_intra`, intraprocedural — `Init.make_call_graph` becomes a no-op),
plus `wtoAnalyzer`/`weakTopologicalOrder`, `callSiteContext`, `opt`, `ccm_backup`.

## Phase 2 (rebuild) deviations

- **llvmlite.ir bakes operands at construction** — reassigning `instr.operands`
  is NOT reflected in the emitted text, so the OCaml's clone-then-`set_operand`
  fix-up can't be reproduced directly. Instead the rebuild emits in
  **reverse-postorder** (a single dominating reaching-def is built before its
  use) with planned PHIs **pre-created empty** at their block and `add_incoming`
  deferred. Same end result (correct SSA), different mechanics.
- The OCaml `set_use` loops operands `for n = 0 to num_operands` (inclusive —
  likely an off-by-one) and forces `num_operands=1` for `switch`. The port
  iterates the actual operands and resolves the dispatcher condition directly.
- `alloca` element type is parsed from the instruction text (`alloca <ty>`) since
  LLVM 20 pointers are opaque.
- The de-flattened output keeps a per-context `switch`/`cond_br` routing to the
  next contexts' entries (faithful to `set_terms`); it is **semantically**
  de-flattened (verified by `llvmlite` `verify()` + structural checks), not
  byte-compared to the OCaml (needs matching LLVM + golden samples).

## Other deliberate choices

- `Z.t` (zarith) → Python `int` (native arbitrary precision).
- OCaml persistent `Map`/`Set` → `dict`/`set`; `add`/`map` on `bbpool`/`cfg`/
  `module` copy-on-write (return new dict) to preserve the snapshot semantics
  fla_analyzer relies on (`bbpool_no_prune`). Per-add O(n); swap for a persistent
  map if it ever matters.
- OCaml `Map` iteration order is ascending key order. Where `pp`/lookup order is
  observable (`module.find`/`main` "last match wins", `metadata` alias dump), the
  port sorts keys to match.
