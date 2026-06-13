# Golden-output parity harness

Compares the Python port's Phase-1 output (CCM / CTG dumps) against the original
OCaml's, on shared `.bc`/`.ll` samples.

## Generating golden output from the OCaml

On a machine with the OCaml toolchain **and an LLVM whose major version matches
llvmlite's** (currently LLVM 20 — see `README_port.md`; pointer typing must
match or the lifted IR will differ):

```bash
# build the OCaml deobfuscator
opam install .
dune build
# run it; it prints <CCM'> ... and <CTG> ... to stdout
./_build/default/transformer/transformer.exe sample.bc <target> <k> <threshold> /tmp/out.ll '' \
    > sample.bc.ocaml.out
```

Split the OCaml stdout into the two dumps and save next to the sample:

- `samples/<name>.ccm.golden` — the `<CCM'>` section
- `samples/<name>.ctg.golden` — the `<CTG>` section

Also add a `samples/<name>.spec` file with a single line:

```
<target_func> <k> <loop_threshold> <state_var>
```

(`state_var` is usually empty — write `-` for empty.)

## Running

```bash
pytest tests/golden -q
```

With no samples present the suite skips. Drop `.bc`/`.ll` files (plus `.spec` and
the `.ccm.golden`/`.ctg.golden` files) into `samples/` to activate it.

## Caveats (why exact bytes may differ)

- **LLVM version**: opaque pointers (LLVM ≥ 15) print `ptr` vs the OCaml's typed
  `i8*`; block-name slot numbering can differ. Use matching LLVM.
- **Iteration order**: OCaml `Map`/`Set` iterate in key (compare) order; the port
  uses insertion order. The harness normalizes by sorting lines, which is coarse —
  if a real diff is ordering-only, tighten `_normalize` rather than the port.
- **stdout `pp` quirks**: a few OCaml `pp` functions emit part of their output via
  `Format.printf` (stdout); the port folds that into the returned string. See
  `docs/port-notes.md`.
