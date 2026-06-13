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

- **Phase 1 (this plan):** lift LLVM → IR, AST passes, abstract-interpretation
  fixpoint, recover CCM (context-call map) / CTG (context-transition graph) and
  export the de-flattened control flow (dot/JSON).
- **Phase 2 (separate plan):** SSA reconstruction + emit the de-flattened `.ll`.

## LLVM version

`llvmlite`'s bundled LLVM major version MUST match the LLVM used to produce the
input `.bc` and to build the OCaml reference (for golden-output comparison).
Recorded once the lifter lands (Task 10): _TBD — fill in `llvm_version_info`_.

## Golden-output validation

See `tests/golden/README.md` (added in Task 14).
