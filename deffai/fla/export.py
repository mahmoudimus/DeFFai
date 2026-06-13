"""Export the recovered de-flattened control flow (the Phase-1 deliverable).

Serializes the CCM (per-context sub-CFGs) and CTG (context-transition graph) into
a stable JSON structure usable from IDA or other tooling. Context keys use a
stable serialization of the context frames (independent of `flactxt.pp`'s
label-assignment state).
"""
from __future__ import annotations

import json

from deffai.fla import ccm, ctg
from deffai.fla.flactxt import Cond


def _elt_str(elt) -> str:
    match elt:
        case Cond(s=s):
            return s
        case _:
            return "empty"


def ctxt_key(c) -> str:
    frames = []
    for frame in c.frames:
        items = ";".join(f"{k}={_elt_str(elt)}" for k, elt in frame)
        frames.append("{" + items + "}")
    return "[" + ",".join(frames) + "]"


def recovered_cfg_json() -> dict:
    contexts = set(ccm.ccm_.keys()) | set(ctg.ctg.keys())
    for nexts in ctg.ctg.values():
        contexts |= nexts

    subcfgs = {ctxt_key(c): cfg for c, cfg in ccm.ccm_.items()}
    edges = []
    for c, nexts in ctg.ctg.items():
        for n in nexts:
            edges.append([ctxt_key(c), ctxt_key(n)])

    return {
        "contexts": sorted(ctxt_key(c) for c in contexts),
        "ctg_edges": sorted(edges),
        "subcfgs": subcfgs,
    }


def write_json(path: str) -> None:
    with open(path, "w") as f:
        json.dump(recovered_cfg_json(), f, indent=2)
