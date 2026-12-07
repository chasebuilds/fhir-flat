"""The generator: seeded, and every rule fires exactly its planted count."""

import json

import pytest

from fhir_flat.analysis import analyze_loaded
from fhir_flat.demo import DEFAULT_SEED, PLANTED, build, write_demo
from fhir_flat.loader import load_inputs
from fhir_flat.rules import RULES


def an_for(demo):
    return analyze_loaded(load_inputs([(n, b) for n, b in demo.files.items()
                                       if n.endswith((".json", ".ndjson"))]))


@pytest.mark.parametrize("rule", list(RULES))
def test_each_rule_fires_exactly_its_planted_count(demo_an, rule):
    assert demo_an.rule_counts[rule] == PLANTED[rule]


def test_nothing_else_fires(demo_an):
    assert len(demo_an.issues) == sum(PLANTED.values()) == 48
    assert set(PLANTED) == set(RULES)


def test_every_planted_count_is_positive():
    assert all(n > 0 for n in PLANTED.values())


def test_same_seed_same_bytes():
    assert build(7).files == build(7).files


def test_default_seed_is_the_committed_one(demo):
    assert demo.files == build(DEFAULT_SEED).files


@pytest.mark.parametrize("seed", [1, 2, 3, 99, 12345])
def test_other_seeds_also_plant_exactly(seed):
    an = an_for(build(seed))
    assert {r: an.rule_counts[r] for r in RULES} == PLANTED


def test_different_seeds_differ():
    assert build(1).files["clinic.json"] != build(2).files["clinic.json"]


def test_files_written(tmp_path):
    paths = write_demo(tmp_path / "d")
    assert sorted(p.name for p in paths) == sorted([
        "clinic.json", "transaction.json", "truncated.json", "Patient.ndjson", "Encounter.ndjson",
        "Observation.ndjson", "Condition.ndjson", "views.toml"])


def test_demo_files_are_lf_and_utf8(demo):
    for name, data in demo.files.items():
        assert b"\r" not in data, name
        data.decode("utf-8")


def test_truncated_file_really_is_unparseable(demo):
    with pytest.raises(json.JSONDecodeError):
        json.loads(demo.files["truncated.json"].decode("utf-8"))


def test_bad_condition_line_is_line_five(demo_an):
    [i] = [x for x in demo_an.issues if x.rule == "FF001" and x.file == "Condition.ndjson"]
    assert i.where == "line 5"


def test_ndjson_files_are_one_object_per_line(demo):
    for name, data in demo.files.items():
        if name.endswith(".ndjson"):
            lines = data.decode("utf-8").splitlines()
            ok = 0
            for line in lines:
                try:
                    assert isinstance(json.loads(line), dict)
                    ok += 1
                except json.JSONDecodeError:
                    pass
            assert ok >= len(lines) - 1


def test_transaction_bundle_has_urn_uuid_references(demo):
    b = json.loads(demo.files["transaction.json"])
    assert b["type"] == "transaction"
    assert all(e["fullUrl"].startswith("urn:uuid:") for e in b["entry"])
    assert all("id" not in e["resource"] for e in b["entry"])


def test_contained_requesters_resolve(demo_an):
    ids = [r[demo_an.tables["medication_requests"][0].index("requester_id")]
           for r in demo_an.tables["medication_requests"][1]]
    assert sum(1 for i in ids if i.startswith("pr-c")) == 3


def test_deceased_patients_have_one_late_encounter_each(demo_an):
    late = [i for i in demo_an.issues if i.rule == "FF014"]
    assert sorted(i.text.split("Patient/")[1].split()[0] for i in late) == ["p101", "p102"]


def test_resource_counts(demo_an):
    assert dict(demo_an.type_counts) == {
        "Condition": 30, "Encounter": 74, "MedicationRequest": 25, "Observation": 208,
        "Organization": 3, "Patient": 42, "Practitioner": 6, "(unknown)": 2}


def test_totals(demo_an):
    t = demo_an.totals
    assert (t["files"], t["bundles"], t["resources"], t["flattened"]) == (7, 2, 390, 388)
    assert (t["issues"], t["errors"], t["warnings"]) == (48, 35, 13)
    assert (t["flagged"], t["clean"], t["unchecked"]) == (49, 341, 0)


def test_drift_paths(demo_an):
    assert [(d.path, d.count) for d in demo_an.drift] == [
        ("Patient.favouriteColor", 3), ("Observation.deviceNote", 2)]


def test_no_clock_is_used():
    import fhir_flat.demo as d

    src = open(d.__file__, encoding="utf-8").read()
    assert "now(" not in src and "today(" not in src and "time()" not in src


def test_codes_are_sample_codes_under_example_org(demo):
    text = demo.files["Observation.ndjson"].decode("utf-8")
    assert "http://example.org/codes/sample-obs" in text and "loinc" not in text.lower()
