import pytest
from jsonflat import Config, ParseError, flatten, unflatten


# ---------- flatten basics ----------

def test_empty_root_dict():
    assert flatten({}) == {"": {}}


def test_empty_root_list():
    assert flatten([]) == {"": []}


def test_scalar_root():
    assert flatten(42) == {"": 42}
    assert flatten("hi") == {"": "hi"}
    assert flatten(None) == {"": None}


def test_flat_dict_bracket_default():
    assert flatten({"a": 1, "b": "x"}) == {"a": 1, "b": "x"}


def test_nested_dict():
    assert flatten({"a": {"b": {"c": 1}}}) == {"a.b.c": 1}


def test_list_bracket_notation():
    assert flatten({"xs": [10, 20, 30]}) == {
        "xs[0]": 10, "xs[1]": 20, "xs[2]": 30,
    }


def test_list_dot_notation():
    cfg = Config(array_notation="dot")
    assert flatten({"xs": [10, 20]}, cfg) == {"xs.0": 10, "xs.1": 20}


def test_root_list_bracket():
    assert flatten([1, 2, [3, 4]]) == {"[0]": 1, "[1]": 2, "[2][0]": 3, "[2][1]": 4}


def test_root_list_dot():
    cfg = Config(array_notation="dot")
    assert flatten([1, 2], cfg) == {"0": 1, "1": 2}


def test_preserve_empty_containers_deep():
    src = {"a": {"b": {}, "c": []}, "d": [{}, [], 1]}
    flat = flatten(src)
    assert flat == {
        "a.b": {}, "a.c": [], "d[0]": {}, "d[1]": [], "d[2]": 1,
    }
    assert unflatten(flat) == src


def test_none_and_bool_preserved():
    src = {"a": None, "b": True, "c": False}
    assert unflatten(flatten(src)) == src


def test_float_and_int_preserved():
    src = {"a": 1, "b": 1.5, "c": -0.0}
    assert unflatten(flatten(src)) == src


def test_unicode_key_and_value():
    src = {"café": "☕", "π": [3, "1", 4]}
    assert unflatten(flatten(src)) == src


# ---------- round-trip fuzz-lite ----------

@pytest.mark.parametrize("src", [
    {},
    [],
    {"a": 1},
    {"a": {"b": {"c": [1, {"d": [None, True, "x"]}, []]}}},
    [[[[[]]]]],
    [{"x": []}, {"y": {}}, [1, 2, 3]],
    {"users": [{"id": 1, "tags": ["a", "b"]}, {"id": 2, "tags": []}]},
])
def test_round_trip_bracket(src):
    assert unflatten(flatten(src)) == src


@pytest.mark.parametrize("src", [
    {},
    {"a": 1},
    {"a": {"b": [1, 2]}},
    {"users": [{"name": "x"}]},
])
def test_round_trip_dot(src):
    cfg = Config(array_notation="dot")
    assert unflatten(flatten(src, cfg), cfg) == src


# ---------- error handling ----------

def test_reject_key_containing_sep():
    with pytest.raises(ValueError, match="separator"):
        flatten({"a.b": 1})


def test_reject_empty_key():
    with pytest.raises(ValueError, match="empty"):
        flatten({"": 1})


def test_reject_bracket_in_key_bracket_mode():
    with pytest.raises(ValueError, match="bracket"):
        flatten({"a[0]": 1})


def test_key_with_bracket_allowed_in_dot_mode():
    cfg = Config(array_notation="dot")
    assert unflatten(flatten({"a[b]": 1}, cfg), cfg) == {"a[b]": 1}


def test_reject_numeric_key_in_dot_mode():
    cfg = Config(array_notation="dot")
    with pytest.raises(ValueError, match="all-digits"):
        flatten({"0": "x"}, cfg)


def test_numeric_key_allowed_in_bracket_mode():
    src = {"0": "x", "1": "y"}
    assert unflatten(flatten(src)) == src


def test_reject_non_string_dict_key():
    with pytest.raises(TypeError):
        flatten({1: "x"})


def test_reject_non_json_leaf():
    with pytest.raises(TypeError):
        flatten({"a": object()})


def test_config_rejects_empty_sep():
    with pytest.raises(ValueError):
        Config(sep="")


def test_config_rejects_bracket_in_sep():
    with pytest.raises(ValueError):
        Config(sep="[", array_notation="bracket")


def test_config_rejects_unknown_notation():
    with pytest.raises(ValueError):
        Config(array_notation="banana")


# ---------- unflatten error paths ----------

def test_unflatten_empty_mapping():
    assert unflatten({}) == {}


def test_unflatten_bare_root_value():
    assert unflatten({"": 5}) == 5
    assert unflatten({"": []}) == []
    assert unflatten({"": {}}) == {}


def test_unflatten_rejects_empty_path_alongside_others():
    with pytest.raises(ParseError):
        unflatten({"": 1, "a": 2})


def test_unflatten_rejects_conflict_dict_vs_list():
    with pytest.raises(ParseError, match="path conflict"):
        unflatten({"a.b": 1, "a[0]": 2})


def test_unflatten_rejects_gap_in_list():
    with pytest.raises(ParseError, match="gap"):
        unflatten({"xs[0]": "a", "xs[2]": "c"})


def test_unflatten_rejects_malformed_segment():
    with pytest.raises(ParseError):
        unflatten({"a.[0]": 1})


def test_unflatten_rejects_empty_segment():
    with pytest.raises(ParseError, match="empty"):
        unflatten({"a..b": 1})


def test_unflatten_custom_separator_roundtrip():
    cfg = Config(sep="/")
    src = {"a": {"b": {"c": [1, 2]}}}
    assert unflatten(flatten(src, cfg), cfg) == src


def test_deep_nesting_round_trip():
    src: dict = {}
    node = src
    for i in range(50):
        node["k" + str(i)] = {}
        node = node["k" + str(i)]
    node["leaf"] = 1
    assert unflatten(flatten(src)) == src
