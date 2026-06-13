from deffai.analyzer import env


def test_find_default_empty():
    e = env.empty()
    assert env.find("%x", e) == ""
    e = env.add("%x", "%canonical", e)
    assert env.find("%x", e) == "%canonical"
    assert env.mem("%x", e) and not env.mem("%y", e)


def test_add_is_immutable():
    e = env.empty()
    e2 = env.add("a", "b", e)
    assert e == {} and e2 == {"a": "b"}


def test_global_and_reset():
    env.reset()
    env.env = env.add("alias", "real", env.env)
    assert env.find("alias", env.env) == "real"
    env.reset()
    assert env.env == {}


def test_pp_sorted():
    e = {"b": "2", "a": "1"}
    assert env.pp(e) == " a -> 1\n b -> 2\n"
