from deffai.ir import cfg


def test_add_is_persistent():
    g = cfg.empty()
    g2 = cfg.add("A", ["B"], g)
    assert g == {}                 # original untouched
    assert cfg.find("A", g2) == ["B"]
    assert cfg.mem("A", g2) and not cfg.mem("A", g)


def test_entry_single():
    g = cfg.empty()
    g = cfg.add("A", ["B"], g)
    g = cfg.add("B", [], g)
    assert cfg.entry(g) == "A"     # A is nobody's successor


def test_entry_largest_key_among_entries():
    # Two entry candidates (X, A) neither a successor; OCaml returns the largest key.
    g = {"A": ["B"], "X": ["B"], "B": []}
    assert cfg.entry(g) == "X"


def test_iter_cfg_visits_each_once():
    g = {"A": ["B", "C"], "B": ["D"], "C": ["D"], "D": []}
    seen = []
    cfg.iter_cfg(lambda b: seen.append(b), "A", g)
    assert sorted(seen) == ["A", "B", "C", "D"]
    assert len(seen) == 4          # D visited once despite two preds
    assert cfg.visit_ == set()     # reset after traversal


def test_pp():
    g = {"A": ["B"], "B": []}
    assert cfg.pp(g) == "A -> B \nB -> \n"
