"""The path engine: every step kind, edge cases and errors."""

import pytest

from fhir_flat.paths import (
    PathError,
    compile_path,
    evaluate,
    first_names,
    locate,
    split_steps,
    text,
    values,
)

DOC = {
    "resourceType": "Observation", "id": "o1", "status": "final",
    "code": {"coding": [{"system": "s1", "code": "a", "display": "A"},
                        {"system": "s2", "code": "b"}], "text": "t"},
    "subject": {"reference": "Patient/p1"},
    "valueQuantity": {"value": 5.5, "unit": "mg"},
    "component": [{"code": {"coding": [{"system": "s1", "code": "c1"}]}, "valueString": "x"},
                  {"code": {"coding": [{"system": "s1", "code": "c2"}]}, "valueInteger": 3}],
    "extension": [{"url": "http://e/1", "valueString": "one"},
                  {"url": "http://e/2", "valueBoolean": True},
                  {"url": "http://e/it's", "valueString": "q"}],
    "identifier": [{"system": "http://x.org/id", "value": "I1", "use": "official"},
                   {"system": "http://y.org/id", "value": "I2"}],
    "flag": True, "empty": [], "zero": 0, "nullish": None,
    "name": [{"given": ["A", "B"], "family": "F"}, {"given": ["C"]}],
}

CASES = [
    ("id", ["o1"]), ("status", ["final"]), ("Status", []), ("code.coding.code", ["a", "b"]),
    ("code.coding.first().code", ["a"]), ("code.coding.last().code", ["b"]),
    ("code.coding[0].code", ["a"]), ("code.coding[1].code", ["b"]),
    ("code.coding[2].code", []), ("code.coding.code[1]", ["b"]), ("code.coding.code[5]", []),
    ("code.coding.where(system='s1').code", ["a"]),
    ("code.coding.where(system = 's1').code", ["a"]),
    ("code.coding.where(system='s2').display", []),
    ("code.coding.where(system!='s1').code", ["b"]),
    ("code.coding.where(system='nope').code", []),
    ("code.coding.where(code='a').display", ["A"]),
    ("code.coding.where(display!='A').code", []),
    ("component.code.coding.code", ["c1", "c2"]),
    ("component.value[x]", ["x", 3]),
    ("component.where(valueInteger=3).code.coding.code", ["c2"]),
    ("component.where(valueInteger=4).code.coding.code", []),
    ("component.where(valueString='x').valueString", ["x"]),
    ("value[x]", [{"value": 5.5, "unit": "mg"}]), ("value[x].value", [5.5]),
    ("val[x]", []), ("effective[x]", []),
    ("valueQuantity.value", [5.5]), ("valueQuantity.value.first()", [5.5]),
    ("valueQuantity.where(value=5.5).unit", ["mg"]),
    ("valueQuantity.where(value=5).unit", []),
    ("valueQuantity.where(unit='mg').value", [5.5]),
    ("extension('http://e/1').valueString", ["one"]),
    ("extension('http://e/2').valueBoolean", [True]),
    ("extension('http://e/3').valueString", []),
    ("extension( 'http://e/1' ).valueString", ["one"]),
    ("extension('http://e/it''s').valueString", ["q"]),
    ("extension.where(url='http://e/2').valueBoolean", [True]),
    ("extension.url", ["http://e/1", "http://e/2", "http://e/it's"]),
    ("identifier.where(system='http://x.org/id').first().value", ["I1"]),
    ("identifier.where(system='http://y.org/id').value", ["I2"]),
    ("identifier.where(use='official').value", ["I1"]),
    ("identifier.where(use!='official').value", []),
    ("name.given", ["A", "B", "C"]), ("name.given[1]", ["B"]), ("name.given[3]", []),
    ("name.first().given.first()", ["A"]), ("name.first().given.last()", ["B"]),
    ("name.last().family", []), ("name.family", ["F"]), ("name[1].given", ["C"]),
    ("name[0].given[1]", ["B"]),
    ("flag", [True]), ("zero", [0]), ("empty", []), ("nullish", []),
    ("missing", []), ("missing.deep.path", []), ("status.id", []), ("flag.x", []),
    ("code.coding.count()", [2]), ("component.count()", [2]), ("missing.count()", [0]),
    ("empty.count()", [0]), ("name.given.count()", [3]),
    ("code.exists()", [True]), ("missing.exists()", [False]), ("empty.exists()", [False]),
    ("missing.empty()", [True]), ("status.empty()", [False]),
    ("id.first()", ["o1"]), ("id.last()", ["o1"]), ("missing.first()", []),
    ("where(flag=true).id", ["o1"]), ("where(flag=false).id", []),
    ("where(status='final').id", ["o1"]), ("where(status!='final').id", []),
    ("where(code.text='t').id", ["o1"]), ("where(zero=0).id", ["o1"]),
    ("where(zero=1).id", []), ("where(zero=0.0).id", ["o1"]),
    ("where(flag='true').id", []), ("where(status=true).id", []),
    ("subject.reference", ["Patient/p1"]), ("subject.where(reference='Patient/p1').reference",
                                            ["Patient/p1"]),
    ("code.coding.system", ["s1", "s2"]), ("code.text", ["t"]),
]


@pytest.mark.parametrize("expr,want", CASES, ids=[c[0] for c in CASES])
def test_evaluate(expr, want):
    assert values(expr, DOC) == want


@pytest.mark.parametrize("expr", [
    "", " ", ".", "a..b", "a.", ".a", "a[", "a[x", "a[-1]", "a[b]", "a[0][1]", "first(", "first(1)",
    "where(", "where(a)", "where(a=)", "where(a=b)", "where(a=='x')", "where('a'='b')",
    "extension()", "extension(x)", "1a", "a-b", "a b", "a.b(c)", "a['x']", "'abc",
    "a.where(x='y)", "a(", "a)", "where(a=1 and b=2)", "a.first()()",
    "extension('x'", "x[ 0 ]", "a[]", "a[" + chr(0x663) + "]"])
def test_bad_paths_raise(expr):
    with pytest.raises(PathError):
        compile_path(expr)


def test_none_path_raises():
    with pytest.raises(PathError):
        compile_path(None)  # type: ignore[arg-type]


@pytest.mark.parametrize("expr,want", [
    ("a.b.c", ["a", "b", "c"]), ("a", ["a"]), ("x.where(u='a.b').y", ["x", "where(u='a.b')", "y"]),
    ("extension('http://a.b/c').v", ["extension('http://a.b/c')", "v"]),
    ("a.where(u='it''s.x')", ["a", "where(u='it''s.x')"]),
    ("a[0].b", ["a[0]", "b"])])
def test_split_steps(expr, want):
    assert split_steps(expr) == want


@pytest.mark.parametrize("expr", ["a'", "a(", "a.where(x='y"])
def test_split_steps_unbalanced(expr):
    with pytest.raises(PathError):
        split_steps(expr)


def test_pointers_follow_the_data():
    got = evaluate("code.coding.code", DOC)
    assert got == [("a", ("code", "coding", 0, "code")), ("b", ("code", "coding", 1, "code"))]


def test_pointer_of_single_object():
    assert evaluate("valueQuantity.unit", DOC) == [("mg", ("valueQuantity", "unit"))]


def test_pointer_of_choice_element_uses_the_real_key():
    assert evaluate("value[x]", DOC)[0][1] == ("valueQuantity",)


def test_pointer_of_extension():
    assert evaluate("extension('http://e/2')", DOC)[0][1] == ("extension", 1)


def test_pointer_after_where_keeps_the_original_index():
    assert evaluate("code.coding.where(system='s2')", DOC)[0][1] == ("code", "coding", 1)


def test_count_pointer_is_empty():
    assert evaluate("name.count()", DOC) == [(2, ())]


def test_evaluate_on_non_dict_is_empty():
    assert evaluate("a.b", "text") == []
    assert evaluate("a", None) == []
    assert evaluate("a", [1, 2]) == []


def test_choice_element_collects_every_match_in_key_order():
    doc = {"valueString": "s", "valueBoolean": True, "value": "plain"}
    assert values("value[x]", doc) == [True, "s"]


def test_lists_of_lists_are_not_expanded_twice():
    assert values("a", {"a": [[1, 2], [3]]}) == [[1, 2], [3]]


def test_none_inside_list_is_skipped():
    assert values("a", {"a": [None, 1]}) == [1]


@pytest.mark.parametrize("v,want", [
    ("x", "x"), (True, "true"), (False, "false"), (3, "3"), (2.5, "2.5"), (0, "0"),
    ({"a": 1}, '{"a":1}'), (["x", 1], '["x",1]'), ("", "")])
def test_text(v, want):
    assert text(v) == want


@pytest.mark.parametrize("expr,want", [
    ("status", ("status", False)), ("value[x].x", ("value", True)),
    ("extension('u').valueString", ("extension", False)), ("a.b", ("a", False)),
    ("name[0].given", ("name", False))])
def test_first_names(expr, want):
    assert first_names(expr) == want


@pytest.mark.parametrize("expr", ["first()", "where(a='b')", "count()"])
def test_first_names_rejects_function_start(expr):
    with pytest.raises(PathError):
        first_names(expr)


@pytest.mark.parametrize("expr,want", [
    ("status", (("status",), False)),
    ("nothere", (("nothere",), True)),
    ("code.coding.system", (("code", "coding", 0, "system"), False)),
    ("code.missing", (("code", "missing"), True)),
    ("code.coding.display", (("code", "coding", 0, "display"), False)),
    ("value[x]", (("valueQuantity",), False)),
    ("effective[x]", (("effective[x]",), True)),
    ("name.given", (("name", 0, "given", 0), False)),
    ("subject.type", (("subject", "type"), True)),
    ("identifier.where(use='x')", (("identifier.where(use='x')",), True))])
def test_locate(expr, want):
    assert locate(DOC, expr) == want


def test_locate_present_but_blank_is_not_missing():
    assert locate({"status": ""}, "status") == (("status",), False)
    assert locate({"name": []}, "name") == (("name",), False)


def test_compile_is_cached():
    assert compile_path("a.b") is compile_path("a.b")
