"""Every rule with failing and passing inputs."""

import pytest
from helpers import (
    DEL,
    SYS,
    bundle,
    cond,
    enc,
    med,
    obs,
    org,
    pat,
    prac,
    rules,
    run,
    run_files,
)

from fhir_flat.rules import RULES

CLEAN = [
    ("patient", lambda: [pat()]),
    ("encounter", lambda: [pat(), enc()]),
    ("observation", lambda: [pat(), obs()]),
    ("condition", lambda: [pat(), cond()]),
    ("medication", lambda: [pat(), med()]),
    ("practitioner", lambda: [prac()]),
    ("organization", lambda: [org()]),
    ("all together", lambda: [pat(), enc(), obs(), cond(), med(), prac(), org()]),
    ("partial birth date", lambda: [pat(birthDate="1980")]),
    ("coded observation value", lambda: [pat(), obs(valueQuantity=DEL, valueString="neg")]),
    ("period without end", lambda: [pat(), enc(period={"start": "2026-01-01T09:00:00Z"})]),
    ("deceased flag only", lambda: [pat(deceasedBoolean=True), enc()]),
    ("encounter before death", lambda: [pat(deceasedDateTime="2026-02-01T00:00:00Z"), enc()]),
    ("observation after birth same day", lambda: [pat(birthDate="2026-01-01"), obs()]),
    ("known extra element ignored by default",
     lambda: [pat(meta={"versionId": "1"}, text={"a": 1})]),
    ("contained resource", lambda: [pat(), obs(contained=[prac("c1")],
                                               performer=[{"reference": "#c1"}])]),
    ("unmapped but known type is skipped", lambda: [{"resourceType": "Location", "id": "l1"}]),
]


@pytest.mark.parametrize("name,build", CLEAN, ids=[c[0] for c in CLEAN])
def test_clean_inputs_have_no_findings(name, build):
    assert rules(build()) == []


CASES = [
    # FF002 / FF003 / FF004
    ("no id", lambda: [pat(rid=None, id=DEL)], ["FF002"]),
    ("blank id", lambda: [pat(id="  ")], ["FF002"]),
    ("non-string id", lambda: [pat(id=5)], ["FF002"]),
    ("dup patient", lambda: [pat("p1"), pat("p1")], ["FF003"]),
    ("dup three times", lambda: [pat("p1"), pat("p1"), pat("p1")], ["FF003", "FF003"]),
    ("same id different type is fine", lambda: [pat("x1"), org("x1")], []),
    ("unknown type", lambda: [{"resourceType": "Patiant", "id": "x"}], ["FF004"]),
    ("lowercase type", lambda: [{"resourceType": "patient", "id": "x"}], ["FF004"]),
    ("missing type", lambda: [{"id": "x"}], ["FF004"]),
    ("non-string type", lambda: [{"resourceType": 5, "id": "x"}], ["FF004"]),
    ("unknown type skips other checks", lambda: [{"resourceType": "Nope"}], ["FF004"]),
    # FF005
    ("dangling subject", lambda: [enc(pid="zz")], ["FF005"]),
    ("dangling in two places", lambda: [obs(pid="zz", encounter={"reference": "Encounter/q"})],
     ["FF005", "FF005"]),
    ("wrong type reference", lambda: [pat(), enc(pid="p1", serviceProvider={
        "reference": "Organization/p1"})], ["FF005"]),
    # FF006
    ("obs no status", lambda: [pat(), obs(status=DEL)], ["FF006"]),
    ("obs no code", lambda: [pat(), obs(code=DEL)], ["FF006"]),
    ("obs no subject", lambda: [obs(subject=DEL)], ["FF006"]),
    ("obs empty status", lambda: [pat(), obs(status="")], ["FF006", "FF011"]),
    ("obs empty code object", lambda: [pat(), obs(code={})], ["FF006"]),
    ("enc no subject", lambda: [enc(subject=DEL)], ["FF006"]),
    ("enc no class", lambda: [pat(), enc(**{"class": DEL})], ["FF006"]),
    ("patient no name", lambda: [pat(name=DEL)], ["FF006"]),
    ("patient no birth", lambda: [pat(birthDate=DEL)], ["FF006"]),
    ("condition no code", lambda: [pat(), cond(code=DEL)], ["FF006"]),
    ("med no intent", lambda: [pat(), med(intent=DEL)], ["FF006"]),
    ("med no medication", lambda: [pat(), med(medicationCodeableConcept=DEL)], ["FF006"]),
    ("med reference medication satisfies choice", lambda: [pat(), med(
        medicationCodeableConcept=DEL, medicationReference={"reference": "Patient/p1"})], []),
    ("prac no name", lambda: [prac(name=DEL)], ["FF006"]),
    ("org no name", lambda: [org(name=DEL)], ["FF006"]),
    ("two missing", lambda: [pat(), obs(status=DEL, code=DEL)], ["FF006", "FF006"]),
    # FF007 / FF008
    ("birth us format", lambda: [pat(birthDate="03/14/1985")], ["FF007"]),
    ("birth number", lambda: [pat(birthDate=19850314)], ["FF007"]),
    ("birth day 30 feb", lambda: [pat(birthDate="1990-02-30")], ["FF008"]),
    ("effective no zone", lambda: [pat(), obs(effectiveDateTime="2026-01-01T09:00:00")], ["FF007"]),
    ("effective space", lambda: [pat(), obs(effectiveDateTime="2026-01-01 09:00")], ["FF007"]),
    ("effective day 31 apr", lambda: [pat(), obs(effectiveDateTime="2026-04-31T09:00:00Z")],
     ["FF008"]),
    ("issued date only is not an instant", lambda: [pat(), obs(issued="2026-01-01")], ["FF007"]),
    ("issued instant fine", lambda: [pat(), obs(issued="2026-01-01T09:00:00Z")], []),
    ("enc start month 13", lambda: [pat(), enc(period={"start": "2026-13-02T08:00:00Z"})],
     ["FF008"]),
    ("condition onset words", lambda: [pat(), cond(onsetDateTime="March 2024")], ["FF007"]),
    ("condition onset partial fine", lambda: [pat(), cond(onsetDateTime="2024-03")], []),
    ("med authored bad", lambda: [pat(), med(authoredOn="yesterday")], ["FF007"]),
    ("deceased bad", lambda: [pat(deceasedDateTime="2026-02-30T00:00:00Z")], ["FF008"]),
    # FF009 / FF010
    ("coding no system", lambda: [pat(), obs(code={"coding": [{"code": "x1"}]})], ["FF009"]),
    ("coding blank system", lambda: [pat(), obs(code={"coding": [{"system": " ", "code": "x"}]})],
     ["FF009"]),
    ("second coding no system", lambda: [pat(), obs(code={"coding": [
        {"system": SYS, "code": "a"}, {"code": "b"}]})], ["FF009"]),
    ("coding in condition", lambda: [pat(), cond(code={"coding": [{"code": "k"}]})], ["FF009"]),
    ("coding in medication", lambda: [pat(), med(medicationCodeableConcept={
        "coding": [{"code": "d"}]})], ["FF009"]),
    ("text-only concept is fine", lambda: [pat(), obs(code={"text": "x"})], []),
    ("unit missing", lambda: [pat(), obs(valueQuantity={"value": 3})], ["FF010"]),
    ("unit blank", lambda: [pat(), obs(valueQuantity={"value": 3, "unit": ""})], ["FF010"]),
    ("unit present", lambda: [pat(), obs(valueQuantity={"value": 3, "unit": "mg"})], []),
    # FF011
    ("obs bad status", lambda: [pat(), obs(status="done")], ["FF011"]),
    ("obs status case", lambda: [pat(), obs(status="Final")], ["FF011"]),
    ("enc bad status", lambda: [pat(), enc(status="completed")], ["FF011"]),
    ("patient bad gender", lambda: [pat(gender="M")], ["FF011"]),
    ("med bad intent", lambda: [pat(), med(intent="request")], ["FF011"]),
    ("med bad status", lambda: [pat(), med(status="ongoing")], ["FF011"]),
    ("condition bad clinical status", lambda: [pat(), cond(clinicalStatus={
        "coding": [{"system": SYS, "code": "ongoing"}]})], ["FF011"]),
    ("condition good clinical status", lambda: [pat(), cond(clinicalStatus={
        "coding": [{"system": SYS, "code": "resolved"}]})], []),
    ("condition bad verification", lambda: [pat(), cond(verificationStatus={
        "coding": [{"system": SYS, "code": "sure"}]})], ["FF011"]),
    # FF012
    ("end before start", lambda: [pat(), enc(period={"start": "2026-01-01T10:00:00Z",
                                                     "end": "2026-01-01T09:00:00Z"})], ["FF012"]),
    ("end equals start", lambda: [pat(), enc(period={"start": "2026-01-01T10:00:00Z",
                                                     "end": "2026-01-01T10:00:00Z"})], []),
    ("end before start across zones", lambda: [pat(), enc(period={
        "start": "2026-01-01T10:00:00+00:00", "end": "2026-01-01T10:30:00+01:00"})], ["FF012"]),
    ("end before start by date", lambda: [pat(), enc(period={"start": "2026-01-02",
                                                             "end": "2026-01-01"})], ["FF012"]),
    ("bad start skips FF012", lambda: [pat(), enc(period={"start": "nope",
                                                          "end": "2026-01-01T09:00:00Z"})],
     ["FF007"]),
    # FF013
    ("obs before birth", lambda: [pat(birthDate="2026-06-01"), obs()], ["FF013"]),
    ("obs before birth by period", lambda: [pat(birthDate="2026-06-01"), obs(
        effectiveDateTime=DEL, effectivePeriod={"start": "2026-01-01T00:00:00Z"})], ["FF013"]),
    ("obs year before birth year", lambda: [pat(birthDate="2027"), obs()], ["FF013"]),
    ("no birth date skips FF013", lambda: [pat(birthDate=DEL), obs()], ["FF006"]),
    ("bad birth date skips FF013", lambda: [pat(birthDate="1990-02-30"), obs()], ["FF008"]),
    ("obs subject missing skips FF013", lambda: [obs(subject=DEL)], ["FF006"]),
    # FF014
    ("encounter after death", lambda: [pat(deceasedDateTime="2025-12-01T00:00:00Z"), enc()],
     ["FF014"]),
    ("two encounters after death", lambda: [pat(deceasedDateTime="2025-12-01T00:00:00Z"),
                                            enc("e1"), enc("e2")], ["FF014", "FF014"]),
    ("encounter same instant as death is fine", lambda: [pat(
        deceasedDateTime="2026-01-01T09:00:00Z"), enc()], []),
    ("bad death date skips FF014", lambda: [pat(deceasedDateTime="x"), enc()], ["FF007"]),
    # FF015
    ("unmapped element", lambda: [pat(favouriteColor="teal")], ["FF015"]),
    ("unmapped element counted once per path", lambda: [pat("p1", favouriteColor="a"),
                                                        pat("p2", favouriteColor="b")], ["FF015"]),
    ("two unmapped paths", lambda: [pat(a1="x", b1="y")], ["FF015", "FF015"]),
    ("unmapped in obs", lambda: [pat(), obs(deviceNote="x")], ["FF015"]),
    ("choice variants mapped", lambda: [pat(deceasedBoolean=False)], []),
]


@pytest.mark.parametrize("name,build,want", CASES, ids=[c[0] for c in CASES])
def test_rule_cases(name, build, want):
    assert rules(build()) == sorted(want)


def test_ff015_counts_resources_and_reports_once():
    an = run([pat("p1", favouriteColor="a"), pat("p2", favouriteColor="b"),
              pat("p3", favouriteColor="c")])
    [i] = an.issues
    assert i.rule == "FF015" and "3 resources" in i.text and an.drift[0].count == 3


def test_ff015_singular_text():
    [i] = run([pat(favouriteColor="a")]).issues
    assert "1 resource but" in i.text


def test_ff015_points_at_first_occurrence():
    an = run([pat("p1"), pat("p2", favouriteColor="a"), pat("p3", favouriteColor="b")])
    assert an.drift[0].where == "entry[1]"


def test_ff003_names_the_first_location():
    an = run([pat("p1"), pat("p1")])
    assert "t.json entry[0]" in an.issues[0].text and an.issues[0].where == "entry[1]"


def test_ff003_across_files():
    an = run_files({"a.json": pat("p1"), "b.json": pat("p1")})
    [i] = an.issues
    assert i.file == "b.json" and "a.json" in i.text


def test_urn_resources_without_id_are_not_ff002():
    p = pat()
    del p["id"]
    an = run_files({"b.json": bundle([p], kind="transaction", urls=["urn:uuid:abc"])})
    assert not an.issues and an.tables["patients"][1][0][0] == "abc"


def test_ff016_mismatched_ndjson_line():
    an = run_files({"Patient.ndjson": [pat("p1"), org("o1")]})
    [i] = an.issues
    assert i.rule == "FF016" and i.where == "line 2"


def test_ff016_not_for_matching_or_unrecognised_file_names():
    assert not run_files({"Patient.ndjson": [pat("p1")]}).issues
    assert not run_files({"export.ndjson": [pat("p1"), org("o1")]}).issues
    assert not run_files({"Patient.000.ndjson": [pat("p1")]}).issues


def test_ff016_numbered_bulk_files_use_the_first_dot_part():
    an = run_files({"Observation.2.ndjson": [pat("p1")]})
    assert [i.rule for i in an.issues] == ["FF016"]


def test_ff016_not_for_json_files():
    assert not run_files({"Patient.json": bundle([pat("p1"), org("o1")])}).issues


def test_ff016_unknown_type_is_only_ff004():
    an = run_files({"Patient.ndjson": [{"resourceType": "Patiant", "id": "x"}]})
    assert [i.rule for i in an.issues] == ["FF004"]


def test_ff001_rule_text_has_position():
    an = run_files({"Patient.ndjson": ['{"a":']})
    assert an.issues[0].text == "not valid JSON at line 1 column 6"


def test_ff010_marks_the_missing_unit_pointer():
    [i] = run([pat(), obs(valueQuantity={"value": 3})]).issues
    assert i.ptr == ("valueQuantity", "unit") and i.missing


def test_ff006_pointer_names_the_missing_element():
    [i] = run([pat(), obs(status=DEL)]).issues
    assert i.ptr == ("status",) and i.missing and i.path == "Observation.status"


def test_ff008_pointer_is_the_value():
    [i] = run([pat(birthDate="1990-02-30")]).issues
    assert i.ptr == ("birthDate",) and not i.missing


def test_unsupported_known_types_are_counted_not_checked():
    an = run([{"resourceType": "Location", "id": "l1", "weird": 1}])
    assert not an.issues and an.type_counts["Location"] == 1 and an.totals["skipped"] == 1


def test_severity_levels():
    assert {r.id for r in RULES.values() if r.severity == "warning"} == {
        "FF009", "FF010", "FF014", "FF015", "FF016"}


def test_rule_ids_are_consecutive_and_have_titles():
    assert list(RULES) == [f"FF{n:03d}" for n in range(1, 17)]
    assert all(r.title and r.severity in ("error", "warning") for r in RULES.values())


def test_issues_sorted_by_rule_then_read_order():
    an = run([pat("p1", birthDate="x"), pat("p2", birthDate="y"), pat("p3", favouriteColor="z"),
              {"resourceType": "Nope"}])
    assert [i.rule for i in an.issues] == ["FF004", "FF007", "FF007", "FF015"]
    assert [i.rid for i in an.issues][1:3] == ["p1", "p2"]


def test_custom_view_changes_required_paths():
    from fhir_flat.views import parse_views

    v = parse_views('[view.p]\nresource = "Patient"\nrequired = ["gender"]\n'
                    '[view.p.columns]\nid = "id"\ngender = "gender"\n'
                    'name = "name.first().family"\nbirth = "birthDate"\n')
    assert [i.rule for i in run([pat(gender=DEL)], v).issues] == ["FF006"]
    assert not run([pat(name=DEL)], v).issues


def test_custom_view_codes_and_dates():
    from fhir_flat.views import parse_views

    v = parse_views('[view.p]\nresource = "Patient"\n[view.p.dates]\n"extension.valueDate" = '
                    '"date"\n[view.p.codes]\ngender = ["x"]\n[view.p.columns]\nid = "id"\n'
                    'name = "name.first().family"\nbirth = "birthDate"\ngender = "gender"\n')
    got = run([pat(extension=[{"url": "u", "valueDate": "nope"}])], v)
    assert sorted(i.rule for i in got.issues) == ["FF007", "FF011"]


def test_two_views_of_one_type_each_report_drift():
    from fhir_flat.views import parse_views

    v = parse_views('[view.a]\nresource = "Patient"\n[view.a.columns]\nid = "id"\n'
                    '[view.b]\nresource = "Patient"\n[view.b.columns]\nid = "id"\n')
    an = run([pat()], v)
    assert {d.view for d in an.drift} == {"a", "b"}


def test_other_types_without_a_view_are_not_checked():
    from fhir_flat.views import parse_views

    v = parse_views('[view.a]\nresource = "Patient"\n[view.a.columns]\nid = "id"\n')
    assert not [i for i in run([pat(), obs(status=DEL)], v).issues if i.rule == "FF006"]


# Review fixes: partial dates are ranges, not their first moment.
PARTIAL = [
    ("end month holds the start", lambda: [pat(), enc(period={
        "start": "2026-01-15T10:00:00Z", "end": "2026-01"})], []),
    ("end day holds the start", lambda: [pat(), enc(period={
        "start": "2026-01-01T09:00:00Z", "end": "2026-01-01"})], []),
    ("end month before the start", lambda: [pat(), enc(period={
        "start": "2026-02-01T10:00:00Z", "end": "2025-12"})], ["FF012"]),
    ("obs year same as birth date", lambda: [pat(birthDate="1980-05-03"), obs(
        effectiveDateTime="1980")], []),
    ("obs year before birth year", lambda: [pat(birthDate="1980-05-03"), obs(
        effectiveDateTime="1979")], ["FF013"]),
    ("obs on the birth day in a zone east of UTC", lambda: [pat(birthDate="1980-05-03"), obs(
        effectiveDateTime="1980-05-03T01:00:00+05:00")], []),
    ("obs instant before birth", lambda: [pat(birthDate="2026-06-01"), obs(
        effectiveDateTime=DEL, effectiveInstant="2026-01-01T00:00:00Z")], ["FF013"]),
    ("death month holds the encounter", lambda: [pat(deceasedDateTime="2026-01"), enc()], []),
    ("death month before the encounter", lambda: [pat(deceasedDateTime="2025-11"), enc()],
     ["FF014"]),
]


@pytest.mark.parametrize("name,build,want", PARTIAL, ids=[c[0] for c in PARTIAL])
def test_partial_dates_compare_as_ranges(name, build, want):
    assert rules(build()) == want


def test_primitive_extension_keys_are_not_drift():
    p = pat(_birthDate={"extension": [{"url": "http://example.org/x", "valueString": "a"}]})
    assert rules([p]) == []
    assert rules([pat(_favouriteColor={"id": "x"})]) == ["FF015"]


def test_ff010_needs_a_value():
    assert rules([pat(), obs(valueQuantity={"code": "mg", "system": "http://unitsofmeasure.org"})]
                 ) == []
    assert rules([pat(), obs(valueQuantity={"value": 0})]) == ["FF010"]


def test_quantity_comparator_has_its_own_column():
    an = run([pat(), obs(valueQuantity={"value": 5, "comparator": "<", "unit": "mg"})])
    head, data = an.tables["observations"]
    row = dict(zip(head, data[0], strict=True))
    assert (row["value_number"], row["value_comparator"]) == ("5", "<")


def test_drift_carriers_are_not_clean():
    an = run([pat(f"p{i}", favouriteColor="x") for i in range(3)] + [pat("p9")])
    t = an.totals
    assert len(an.issues) == 1 and (t["flagged"], t["clean"], t["unchecked"]) == (3, 1, 0)


def test_unchecked_types_are_not_called_clean():
    loc = {"resourceType": "Location", "id": "l1"}
    t = run([pat(), loc]).totals
    assert (t["resources"], t["flagged"], t["clean"], t["unchecked"]) == (2, 0, 1, 1)
