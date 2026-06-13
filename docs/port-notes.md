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

## Other deliberate choices

- `Z.t` (zarith) → Python `int` (native arbitrary precision).
- OCaml persistent `Map`/`Set` → `dict`/`set`; `add`/`map` on `bbpool`/`cfg`/
  `module` copy-on-write (return new dict) to preserve the snapshot semantics
  fla_analyzer relies on (`bbpool_no_prune`). Per-add O(n); swap for a persistent
  map if it ever matters.
- OCaml `Map` iteration order is ascending key order. Where `pp`/lookup order is
  observable (`module.find`/`main` "last match wins", `metadata` alias dump), the
  port sorts keys to match.
