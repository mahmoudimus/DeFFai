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

## Unnamed/numbered blocks & values (clang -O0) — bug fix

Real `clang -O0` IR uses **unnamed, numbered** blocks (`8:`, `13:`) and SSA
values (`%9`, `%12`), and llvmlite reports `.name == ""` for ALL of them. The
initial lifter (`transform._bbname`) and `rebuild/origfn` keyed identity on
`.name`, so every numbered block collapsed to `"entry"` and every value to `""`
— the lift produced a 2-block function and the rebuild crashed. Fixed by
identifying blocks/values from their **printed text** (the OCaml's original
`get_bbname`/`get_name` approach): a block label (`"entry"` for the unnamed
entry, `"8"`/`"13"` for numbered), and an SSA result name (`"%9"`) that matches
between a def and its operand uses. Regression test: `tests/rebuild/test_unnamed_blocks.py`.
(Earlier hand-written samples used *named* blocks, which hid this.)

## Nested / multi-dispatcher functions need k >= nesting depth

For functions with **nested dispatchers** (multiple state variables), the CTG is
over-approximate at low `k` — the context only remembers the last `k` switch
values, so at `k=1` it cannot tell an outer dispatcher's cases (0/1/2) from an
inner one's (0/1/2), and the rebuilt dispatcher `switch` gets duplicate case
values. The rebuild now raises a clear error in that case ("increase k").
`k >= dispatcher nesting depth` produces valid, verified output (validated on
`nested_dispatchers.x86_64.{bc,ll}`: `nested_simple`/`nested_parallel`/
`nested_shared_blocks` at k=2, `nested_deep` (3 levels) at k=2). This matches the
intent of DeFFai's k-switch context sensitivity. (The single-dispatcher OLLVM
shape works at k=1.)

## Other deliberate choices

- `Z.t` (zarith) → Python `int` (native arbitrary precision).
- OCaml persistent `Map`/`Set` → `dict`/`set`; `add`/`map` on `bbpool`/`cfg`/
  `module` copy-on-write (return new dict) to preserve the snapshot semantics
  fla_analyzer relies on (`bbpool_no_prune`). Per-add O(n); swap for a persistent
  map if it ever matters.
- OCaml `Map` iteration order is ascending key order. Where `pp`/lookup order is
  observable (`module.find`/`main` "last match wins", `metadata` alias dump), the
  port sorts keys to match.
