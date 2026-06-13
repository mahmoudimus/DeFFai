"""Golden-output parity harness (OCaml vs Python). Skips when no samples present.

Drop samples into tests/golden/samples/ alongside `<name>.spec` and
`<name>.ccm.golden` / `<name>.ctg.golden`. See README.md.
"""
import glob
import os

import pytest
import llvmlite.binding as llvm

from deffai.fla import fla_analyzer, ccm, ctg

SAMPLES_DIR = os.path.join(os.path.dirname(__file__), "samples")


def _samples():
    if not os.path.isdir(SAMPLES_DIR):
        return []
    out = []
    for ext in ("*.ll", "*.bc"):
        out += glob.glob(os.path.join(SAMPLES_DIR, ext))
    return sorted(out)


def _spec(path):
    spec = path + ".spec"
    if os.path.exists(spec):
        parts = open(spec).read().split()
        target = parts[0]
        k = int(parts[1])
        thr = int(parts[2])
        sv = "" if len(parts) < 4 or parts[3] == "-" else parts[3]
        return target, k, thr, sv
    return ("f", 1, 10, "")


def _normalize(text: str) -> str:
    # coarse: sorted, de-duplicated, non-blank lines (ordering is not significant)
    return "\n".join(sorted({ln.rstrip() for ln in text.splitlines() if ln.strip()}))


def test_samples_present():
    if not _samples():
        pytest.skip("no .bc/.ll samples in tests/golden/samples/ — see tests/golden/README.md")


@pytest.mark.parametrize("sample", _samples())
def test_golden(sample, tmp_path):
    target, k, thr, sv = _spec(sample)
    if sample.endswith(".ll"):
        module = llvm.parse_assembly(open(sample).read())
    else:
        module = llvm.parse_bitcode(open(sample, "rb").read())

    fla_analyzer.analyze(target, k, thr, sv, module, dot_path=str(tmp_path / "ctg.dot"))

    ccm_golden = sample + ".ccm.golden"
    ctg_golden = sample + ".ctg.golden"
    if not (os.path.exists(ccm_golden) and os.path.exists(ctg_golden)):
        pytest.skip(f"no golden files for {os.path.basename(sample)}")

    assert _normalize(ccm.pp_()) == _normalize(open(ccm_golden).read())
    assert _normalize(ctg.pp()) == _normalize(open(ctg_golden).read())
