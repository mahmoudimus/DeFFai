"""CLI entry point. Phase 1: recover CCM/CTG and export the de-flattened CFG.

Usage (mirrors the OCaml transformer arguments):
    python -m deffai <in.bc|.ll> <target_func> <k> <loop_threshold> <out.json> <state_var>

The OCaml's <.ll output> slot here receives the recovered control flow as JSON;
the CTG is also written as <out>.ctg.dot, and CCM/CTG dumps go to stdout. (The
.ll rebuild is Phase 2.)
"""
from __future__ import annotations

import sys

from deffai import llvm_read as L
from deffai.fla import ccm, ctg, export, fla_analyzer


def main(argv) -> int:
    if len(argv) < 7:
        print(
            "usage: python -m deffai <in.bc|.ll> <target_func> <k> "
            "<loop_threshold> <out.json> <state_var>",
            file=sys.stderr,
        )
        return 2

    in_path, target, k_s, thr_s, out, state_var = argv[1:7]
    k, thr = int(k_s), int(thr_s)

    if in_path.endswith(".ll"):
        with open(in_path, "r") as f:
            module = L.parse_assembly(f.read())
    else:
        with open(in_path, "rb") as f:
            module = L.parse_bitcode(f.read())

    dot_path = out + ".ctg.dot"

    if out.endswith(".ll"):
        # Phase 2: emit the rebuilt, de-flattened .ll (runs Phase-1 analysis first).
        from deffai.rebuild import build
        ll = build.rebuild(target, k, thr, state_var, module, dot_path=dot_path)
        with open(out, "w") as f:
            f.write(ll)
        sys.stdout.write(ccm.pp_())
        sys.stdout.write(ctg.pp())
        print(f"[deffai] de-flattened .ll -> {out} ; CTG dot -> {dot_path}", file=sys.stderr)
        return 0

    # Phase 1: recover CCM/CTG and export the de-flattened control flow as JSON.
    fla_analyzer.analyze(target, k, thr, state_var, module, dot_path=dot_path)
    sys.stdout.write(ccm.pp_())
    sys.stdout.write(ctg.pp())
    export.write_json(out)
    print(f"[deffai] recovered CFG -> {out} ; CTG dot -> {dot_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
