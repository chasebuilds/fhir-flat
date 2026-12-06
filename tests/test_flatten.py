"""Flattening: columns, references, multi-values, source and the id fallback."""

import pytest
from helpers import bundle, cond, enc, make, med, obs, org, pat, prac, run, run_files

from fhir_flat.util import to_csv
from fhir_flat.views import parse_views


def rows(an, view):
    head, data = an.tables[view]
    return [dict(zip(head, r, strict=True)) for r in data]


def test_patient_row():
    p = pat("p1", identifier=[{"system": "http://example.org/fhir/mrn", "value": "TM100001"}],
            address=[{"city": "Testville", "state": "ZZ"}], active=True)
    [r] = rows(run([p]), "patients")
    assert r["id"] == "p1" and r["mrn"] == "TM100001" and r["family"] == "Testpatient"
    assert r["city"] == "Testville" and r["active"] == "true" and r["birth_date"] == "1980-01-01"


def test_given_name_is_first_given():
    [r] = rows(run([pat(name=[{"family": "F", "given": ["A", "B"]}])]), "patients")
    assert r["given"] == "A"


def test_mrn_picks_the_right_system():
    ids = [{"system": "http://other", "value": "X"},
           {"system": "http://example.org/fhir/mrn", "value": "M1"}]
    assert rows(run([pat(identifier=ids)]), "patients")[0]["mrn"] == "M1"


def test_extension_column():
    p = pat(extension=[{"url": "http://example.org/fhir/ext/ethnicity", "valueString": "g1"}])
    assert rows(run([p]), "patients")[0]["ethnicity"] == "g1"


def test_deceased_choice_element():
    assert rows(run([pat(deceasedDateTime="2025-01-01T00:00:00Z")]), "patients")[0][
        "deceased"] == "2025-01-01T00:00:00Z"
    assert rows(run([pat(deceasedBoolean=False)]), "patients")[0]["deceased"] == "false"


def test_reference_columns_resolve_to_ids():
    an = run([pat("p1"), org("org1"), prac("pr1"),
              enc("e1", "p1", serviceProvider={"reference": "Organization/org1"},
                  participant=[{"individual": {"reference": "Practitioner/pr1"}}])])
    [r] = rows(an, "encounters")
    assert (r["patient_id"], r["provider_id"], r["practitioner_id"]) == ("p1", "org1", "pr1")


def test_unresolved_reference_is_blank():
    [r] = rows(run([enc("e1", "zz")]), "encounters")
    assert r["patient_id"] == ""


def test_reference_of_wrong_type_is_blank():
    an = run([org("x1"), enc("e1", "x1")])
    assert rows(an, "encounters")[0]["patient_id"] == ""


def test_absolute_reference_resolves():
    e = enc("e1")
    e["subject"] = {"reference": "http://example.org/fhir/Patient/p1"}
    assert rows(run([pat("p1"), e]), "encounters")[0]["patient_id"] == "p1"


def test_contained_reference_resolves_to_the_contained_id():
    m = med(contained=[prac("c1")], requester={"reference": "#c1"})
    assert rows(run([pat(), m]), "medication_requests")[0]["requester_id"] == "c1"


def test_urn_uuid_reference_resolves_to_the_uuid_id():
    p = pat()
    del p["id"]
    e = enc("e1")
    e["subject"] = {"reference": "urn:uuid:aa-bb"}
    an = run_files({"b.json": bundle([p, e], "transaction", ["urn:uuid:aa-bb", None])})
    assert rows(an, "encounters")[0]["patient_id"] == "aa-bb"
    assert rows(an, "patients")[0]["id"] == "aa-bb"


def test_multi_values_are_joined_with_semicolons():
    p = pat(name=[{"family": "A"}, {"family": "B"}])
    views = parse_views('[view.p]\nresource = "Patient"\n[view.p.columns]\nid = "id"\n'
                        'fams = "name.family"\n')
    assert rows(run([p], views), "p")[0]["fams"] == "A;B"


def test_reference_values_are_deduplicated():
    views = parse_views('[view.o]\nresource = "Observation"\n[view.o.columns]\nid = "id"\n'
                        'who = { path = "performer", ref = "Practitioner" }\n')
    o = obs(performer=[{"reference": "Practitioner/pr1"}, {"reference": "Practitioner/pr1"},
                       {"reference": "Practitioner/pr2"}])
    got = rows(run([pat(), prac("pr1"), prac("pr2"), o], views), "o")
    assert got[0]["who"] == "pr1;pr2"


def test_observation_row():
    o = obs(category=[{"coding": [{"system": "s", "code": "laboratory"}]}],
            valueQuantity={"value": 6.1, "unit": "mmol/L"},
            referenceRange=[{"low": {"value": 3.5}, "high": {"value": 5.1}}],
            interpretation=[{"coding": [{"system": "s", "code": "H"}]}],
            issued="2026-01-01T10:00:00Z")
    [r] = rows(run([pat(), enc(), o]), "observations")
    assert (r["category"], r["code"]) == ("laboratory", "x1")
    assert r["code_system"] == "http://example.org/codes/sample"
    assert (r["value_number"], r["value_unit"]) == ("6.1", "mmol/L")
    assert (r["ref_low"], r["ref_high"], r["interpretation"]) == ("3.5", "5.1", "H")
    assert r["patient_id"] == "p1" and r["effective"] == "2026-01-01T09:30:00Z"


def test_integer_and_float_values_render_plainly():
    [r] = rows(run([pat(), obs(valueQuantity={"value": 7, "unit": "x"})]), "observations")
    assert r["value_number"] == "7"


def test_string_and_coded_values():
    o = obs(valueQuantity=None, valueString="positive")
    del o["valueQuantity"]
    [r] = rows(run([pat(), o]), "observations")
    assert r["value_string"] == "positive" and r["value_number"] == ""


def test_condition_row():
    c = cond(verificationStatus={"coding": [{"system": "s", "code": "confirmed"}]},
             onsetDateTime="2024-01-01", recordedDate="2025-01-01")
    [r] = rows(run([pat(), c]), "conditions")
    assert (r["clinical_status"], r["verification_status"], r["code"]) == (
        "active", "confirmed", "k1")
    assert (r["onset"], r["recorded"], r["patient_id"]) == ("2024-01-01", "2025-01-01", "p1")


def test_medication_row():
    m = med(dosageInstruction=[{"text": "1 daily"}], authoredOn="2026-01-01T00:00:00Z",
            requester={"reference": "Practitioner/pr1"})
    [r] = rows(run([pat(), prac("pr1"), m]), "medication_requests")
    assert (r["medication_code"], r["dose_text"], r["requester_id"]) == ("d1", "1 daily", "pr1")


def test_practitioner_and_organization_rows():
    pr = prac(identifier=[{"system": "http://example.org/fhir/practitioner-id", "value": "PR-1"}],
              active=False, qualification=[{"code": {"coding": [{"system": "s", "code": "MD"}]}}])
    [r] = rows(run([pr]), "practitioners")
    assert (r["practitioner_no"], r["active"], r["qualification"]) == ("PR-1", "false", "MD")
    og = org("o2", partOf={"reference": "Organization/org1"}, address=[{"city": "C"}])
    [r2] = rows(run([org("org1"), og]), "organizations")[1:]
    assert r2["part_of"] == "org1" and r2["city"] == "C"


def test_source_column_names_file_and_where():
    an = run_files({"a.json": bundle([pat("p1")]), "P.json": pat("p2"),
                    "Patient.ndjson": [pat("p3")]})
    assert [r["source"] for r in rows(an, "patients")] == [
        "a.json#entry[0]", "P.json", "Patient.ndjson#line 1"]


def test_head_ends_with_source():
    head, _ = run([pat()]).tables["patients"]
    assert head[-1] == "source" and head[0] == "id"


def test_tables_exist_for_every_view_even_when_empty():
    an = run([pat()])
    assert set(an.tables) == set(an.views) and an.tables["observations"][1] == []


def test_row_order_is_read_order():
    an = run([pat("p9"), pat("p1")])
    assert [r["id"] for r in rows(an, "patients")] == ["p9", "p1"]


def test_unsupported_types_produce_no_rows():
    an = run([{"resourceType": "Location", "id": "l1"}, pat()])
    assert an.totals["flattened"] == 1


def test_csv_quotes_commas_and_has_lf_only():
    an = run([pat(name=[{"family": "A, B", "given": ['say "hi"']}])])
    out = to_csv(an.tables["patients"])
    assert '"A, B"' in out and '"say ""hi"""' in out and "\r" not in out


def test_object_values_become_compact_json():
    views = parse_views('[view.p]\nresource = "Patient"\n[view.p.columns]\nid = "id"\n'
                        'n = "name.first()"\n')
    assert rows(run([pat()], views), "p")[0]["n"] == '{"family":"Testpatient"}'


def test_count_and_exists_functions_in_columns():
    views = parse_views('[view.p]\nresource = "Patient"\n[view.p.columns]\nid = "id"\n'
                        'n = "name.count()"\nhas = "address.exists()"\n')
    got = rows(run([pat()], views), "p")[0]
    assert got["n"] == "1" and got["has"] == "false"


def test_blank_strings_are_not_values():
    views = parse_views('[view.p]\nresource = "Patient"\n[view.p.columns]\nid = "id"\n'
                        'g = "gender"\n')
    assert rows(run([pat(gender="  ")], views), "p")[0]["g"] == ""


def test_false_and_zero_are_values():
    views = parse_views('[view.p]\nresource = "Patient"\n[view.p.columns]\nid = "id"\n'
                        'a = "active"\nz = "zero"\n')
    got = rows(run([make(pat(), active=False, zero=0)], views), "p")[0]
    assert got["a"] == "false" and got["z"] == "0"


@pytest.mark.parametrize("view", ["patients", "encounters", "observations", "conditions",
                                  "medication_requests", "practitioners", "organizations"])
def test_demo_views_have_rows(demo_an, view):
    assert len(demo_an.tables[view][1]) > 0
