from deffai.fla import ccm, ctg, flactxt, export
from deffai.fla.flactxt import FlaCtxt, Cond


def setup_function(_):
    ccm.reset()
    ctg.reset()


def test_ctxt_key_stable():
    assert export.ctxt_key(flactxt.empty()) == "[]"
    assert export.ctxt_key(FlaCtxt(((("sw", Cond("1")),),))) == "[{sw=1}]"


def test_recovered_cfg_json():
    empty = flactxt.empty()
    c1 = FlaCtxt(((("sw", Cond("1")),),))
    ccm.ccm_ = {empty: {"A": ["B"], "B": []}, c1: {"C": []}}
    ctg.ctg = {empty: {c1}}

    j = export.recovered_cfg_json()
    assert "[]" in j["contexts"]
    assert "[{sw=1}]" in j["contexts"]
    assert ["[]", "[{sw=1}]"] in j["ctg_edges"]
    assert j["subcfgs"]["[]"] == {"A": ["B"], "B": []}
    assert j["subcfgs"]["[{sw=1}]"] == {"C": []}
