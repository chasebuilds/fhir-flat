"""Completeness: fill rate, distinct values, top values and top codes by system."""

from helpers import obs, pat, run

from fhir_flat.views import parse_views


def comp(an, view):
    return next(c for c in an.completeness if c["view"] == view)


def col(an, view, name):
    return next(c for c in comp(an, view)["columns"] if c["name"] == name)


def test_fill_rate_counts_non_empty_cells():
    an = run([pat("p1", gender="male"), pat("p2"), pat("p3", gender="male"), pat("p4", gender="")])
    c = col(an, "patients", "gender")
    assert c["filled"] == 3 and c["rate"] == 0.75


def test_distinct_and_top_values_sorted_by_count_then_value():
    an = run([pat("p1", gender="male"), pat("p2", gender="female"), pat("p3", gender="male"),
              pat("p4", gender="other"), pat("p5", gender="female")])
    c = col(an, "patients", "gender")
    assert c["distinct"] == 3 and c["top"] == [["female", 2], ["male", 2], ["other", 1]]


def test_top_values_are_capped_at_three():
    an = run([pat(f"p{i}", gender=g) for i, g in enumerate("abcde")])
    assert len(col(an, "patients", "gender")["top"]) == 3


def test_empty_view_has_zero_rates():
    c = col(run([pat()]), "observations", "status")
    assert c["rate"] == 0.0 and c["filled"] == 0 and comp(run([pat()]), "observations")["rows"] == 0


def test_unresolved_reference_counts_as_empty():
    an = run([obs(pid="zz")])
    assert col(an, "observations", "patient_id")["filled"] == 0


def test_every_view_is_reported_in_view_order():
    an = run([pat()])
    assert [c["view"] for c in an.completeness] == list(an.views)


def test_codes_grouped_by_system_most_used_first():
    o1 = obs("o1", code={"coding": [{"system": "http://s/a", "code": "x", "display": "X"}]})
    o2 = obs("o2", code={"coding": [{"system": "http://s/a", "code": "x"}]})
    o3 = obs("o3", code={"coding": [{"system": "http://s/b", "code": "y"}]})
    o4 = obs("o4", code={"coding": [{"system": "http://s/a", "code": "z"}]})
    codes = comp(run([pat(), o1, o2, o3, o4]), "observations")["codes"]
    assert [(c["system"], c["code"], c["count"]) for c in codes][:3] == [
        ("http://s/a", "x", 2), ("http://s/a", "z", 1), ("http://s/b", "y", 1)]
    assert codes[0]["display"] == "X"


def test_coding_without_system_is_grouped_under_a_label():
    o = obs(code={"coding": [{"code": "x"}]})
    codes = comp(run([pat(), o]), "observations")["codes"]
    assert codes[0]["system"] == "(no system)"


def test_top_codes_are_three_per_system():
    obss = [obs(f"o{i}", code={"coding": [{"system": "s", "code": f"c{i}"}]}) for i in range(6)]
    codes = comp(run([pat(), *obss]), "observations")["codes"]
    assert len([c for c in codes if c["system"] == "s"]) == 3


def test_contained_codes_are_not_counted():
    o = obs(contained=[{"resourceType": "Practitioner", "id": "c1",
                        "qualification": [{"code": {"coding": [{"system": "q", "code": "MD"}]}}]}])
    codes = comp(run([pat(), o]), "observations")["codes"]
    assert all(c["system"] != "q" for c in codes)


def test_view_without_codes_has_none():
    assert comp(run([pat()]), "patients")["codes"] == []


def test_custom_view_completeness():
    v = parse_views('[view.a]\nresource = "Patient"\n[view.a.columns]\nid = "id"\n'
                    'g = "gender"\n')
    an = run([pat("p1"), pat("p2", gender="male")], v)
    assert [c["name"] for c in comp(an, "a")["columns"]] == ["id", "g"]
    assert col(an, "a", "g")["rate"] == 1.0


def test_rate_is_rounded_to_four_places():
    an = run([pat(f"p{i}", gender="male" if i == 0 else "") for i in range(3)])
    assert col(an, "patients", "gender")["rate"] == 0.3333


def test_demo_completeness_numbers(demo_an):
    c = next(x for x in demo_an.completeness if x["view"] == "observations")
    assert c["rows"] == 208
    assert next(x for x in c["columns"] if x["name"] == "status")["rate"] == 0.9952
