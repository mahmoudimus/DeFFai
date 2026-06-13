"""FLA analysis orchestration. Port of transformer/fla_analyzer.ml.

Wires Phase 1 end-to-end: lift -> prune (transform3) -> fla-prune (transform4) ->
abstract-interpretation fixpoint -> CCM + CTG. Keeps un-pruned snapshots
(`module_no_prune`, `bbpool_no_prune`) for CCM, exactly as the OCaml does.
"""
from __future__ import annotations

from deffai.analyzer import env
from deffai.analyzer import init as init_mod
from deffai.analyzer import llvm_analyzer as Analyzer
from deffai.analyzer import states as States
from deffai.fla import ccm, ctg, flactxt
from deffai.transform import transform4
from deffai.ir import bbpool
from deffai.ir import module_ as Module


# OCaml refs: snapshots taken before pruning
module_no_prune: dict = {}
bbpool_no_prune: dict = {}


def reset() -> None:
    global module_no_prune, bbpool_no_prune
    module_no_prune = {}
    bbpool_no_prune = {}
    bbpool.reset()
    env.reset()
    flactxt.reset()
    init_mod.reset()
    Analyzer.reset()
    transform4.reset()
    ccm.reset()
    ctg.reset()


def init(state_var: str, llvm_module) -> None:
    global module_no_prune, bbpool_no_prune
    ast = init_mod.init(llvm_module)
    module_no_prune = ast.function_map
    bbpool_no_prune = bbpool.pool        # un-pruned snapshot (copy-on-write keeps it valid)
    init_mod.transform_prune()
    init_mod.transform_fla(state_var)
    init_mod.make_llm()
    init_mod.make_call_graph()


def analyze(target_name: str, k: int, loop_threshold: int, state_var: str,
            llvm_module, dot_path: str = "ctg.dot") -> None:
    reset()
    flactxt.ctxt_val = state_var
    init(state_var, llvm_module)

    init_mem = Analyzer.init(init_mod.m())
    target_f = Module.find(target_name, init_mod.llmodule())
    target_f_no_prune = Module.find(target_name, module_no_prune)
    entry = bbpool.find(target_f.entry, bbpool.pool)

    flactxt.fname = target_f.function_name
    flactxt.set_size(k)
    Analyzer.LoopCounter.set_max_count(loop_threshold)

    init_states = States.update((entry, flactxt.empty()), init_mem, States.empty())
    Analyzer.analyze(entry, init_states)
    s = Analyzer.summary

    ccm.make(target_f_no_prune, target_f, s, bbpool_no_prune)
    ctg.make(target_f_no_prune, s, dot_path)
