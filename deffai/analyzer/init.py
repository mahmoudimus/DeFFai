"""Analysis-time module state. Port of the state holders in
src/analyzer/init.ml (`mm`/`llm`/`cg` refs + `m`/`llmodule`/`call_graph`).

The orchestration functions (`init`, `transform_*`, `make_llm`, ...) are added in
Task 13 (fla_analyzer wiring). For now this just holds the lifted module so `tf`
and friends can resolve `Init.llmodule()`.
"""
from __future__ import annotations

# OCaml refs: mm (Module.t), llm (function_map), cg (call graph)
mm = None
llm = None
cg = None


def reset() -> None:
    global mm, llm, cg
    mm = None
    llm = None
    cg = None


def m():
    if mm is None:
        raise ValueError("Init.init first")
    return mm


def llmodule():
    if llm is None:
        raise ValueError("Init.init first")
    return llm


def call_graph():
    if cg is None:
        raise ValueError("Init.init first")
    return cg
