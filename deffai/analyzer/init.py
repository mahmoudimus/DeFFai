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


# --- orchestration (port of the rest of init.ml) --------------------------- #
def init(llvm_module):
    """Lift a parsed llvmlite module into the CaLLi AST and stash it."""
    from deffai.transform import transform
    global mm
    ast = transform.transform_module(llvm_module)
    mm = ast
    return ast


def transform_prune() -> None:
    from deffai.transform import transform3
    global mm
    mm = transform3.add_prune_node(m())


def transform_fla(var: str) -> None:
    from deffai.transform import transform4
    global mm
    mm = transform4.transform_fla(m(), var)


def make_llm() -> None:
    global llm
    llm = m().function_map


def make_call_graph() -> None:
    # No-op: the FLA analysis is intraprocedural (Icfg.next_intra); the call
    # graph is unused on this path. See docs/port-notes.md.
    return None
