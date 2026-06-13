# DeFFai — Python port (in progress)

A faithful Python port of the OCaml DeFFai CFF deobfuscator (abstract
interpretation over LLVM IR). Runs standalone on `.bc`/`.ll` files.

See the design and plan:
- `docs/superpowers/specs/2026-06-12-deffai-python-port-design.md`
- `docs/superpowers/plans/2026-06-12-deffai-python-port-phase1.md`

## Setup

```bash
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install -U pip pytest
# llvmlite is only needed once the lifter (Task 10) lands:
# python -m pip install llvmlite
```

## Run tests

```bash
. .venv/bin/activate
pytest
```

## Scope

- **Phase 1:** lift LLVM → IR, AST passes, abstract-interpretation fixpoint,
  recover CCM (context-call map) / CTG (context-transition graph) and export the
  de-flattened control flow (dot/JSON). `python -m deffai in.bc f K T out.json ''`
- **Phase 2:** reconstruct the de-flattened function with `llvmlite.ir` and emit a
  verified `.ll` (DeFFai's actual product). `python -m deffai in.bc f K T out.ll ''`
  — when `<out>` ends in `.ll` the CLI runs the rebuild and writes the
  de-flattened, `verify()`-checked module.

## LLVM version

`llvmlite`'s bundled LLVM major version MUST match the LLVM used to produce the
input `.bc` and to build the OCaml reference (for golden-output comparison).
Recorded: **llvmlite 0.47.0 / LLVM 20.1.8** (opaque pointers — a pointer type
prints as `ptr`). The OCaml reference was built against an older LLVM with typed
pointers (`i8*`); for byte-exact golden comparison, regenerate the OCaml `.bc`
inputs and outputs with LLVM 20, or accept that pointer *element* types differ
(they don't affect the analysis — `Type.get_bitwidth(Pointer) == 8`).

## Golden-output validation

See `tests/golden/README.md` (added in Task 14).
