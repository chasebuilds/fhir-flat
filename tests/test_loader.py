"""Reading files: bundles, single resources, arrays, NDJSON and bad input."""

import json

import pytest
from helpers import bundle, obs, pat, run_files

from fhir_flat.loader import InputError, load, load_inputs, read_inputs


def test_bundle_entries_become_items_with_where():
    an = run_files({"b.json": bundle([pat("p1"), pat("p2")])})
    assert [(i.rtype, i.eid, i.where, i.bundle) for i in an.items] == [
        ("Patient", "p1", "entry[0]", 1), ("Patient", "p2", "entry[1]", 1)]


def test_single_resource_file_has_empty_where():
    an = run_files({"p.json": pat("p1")})
    assert an.items[0].where == "" and an.items[0].bundle is None


def test_json_array_is_read_as_resources():
    an = run_files({"a.json": [pat("p1"), pat("p2")]})
    assert [i.where for i in an.items] == ["[0]", "[1]"]


def test_array_may_hold_bundles():
    an = run_files({"a.json": [bundle([pat("p1")])]})
    assert an.items[0].where == "[0] entry[0]" and an.bundles == 1


def test_ndjson_lines_are_numbered_and_blanks_skipped():
    an = run_files({"Patient.ndjson": [pat("p1"), "", pat("p2")]})
    assert [i.where for i in an.items] == ["line 1", "line 3"]


def test_ndjson_bundle_line_expands():
    an = run_files({"x.ndjson": [bundle([pat("p1")])]})
    assert an.items[0].where == "line 1 entry[0]" and an.bundles == 1


def test_bad_ndjson_line_is_ff001_and_others_still_read():
    an = run_files({"Patient.ndjson": [pat("p1"), '{"resourceType":', pat("p2")]})
    assert [i.eid for i in an.items] == ["p1", "p2"]
    bad = [i for i in an.issues if i.rule == "FF001"]
    assert len(bad) == 1 and bad[0].where == "line 2"


def test_bad_json_file_is_ff001_with_position_and_no_items():
    an = run_files({"x.json": '{"resourceType": "Patient",\n "id": '})
    assert not an.items
    assert [i.text for i in an.issues] == ["not valid JSON at line 2 column 8"]


def test_empty_json_file_is_ff001():
    assert [i.rule for i in run_files({"x.json": ""}).issues] == ["FF001"]


def test_empty_ndjson_file_is_fine():
    an = run_files({"Patient.ndjson": ""})
    assert not an.issues and not an.items


def test_bom_and_crlf_are_accepted():
    data = b"\xef\xbb\xbf" + json.dumps(pat("p1")).encode() + b"\r\n"
    assert [i.eid for i in run_files({"p.json": data}).items] == ["p1"]
    nd = (json.dumps(pat("p1")) + "\r\n" + json.dumps(pat("p2")) + "\r\n").encode()
    assert [i.eid for i in run_files({"Patient.ndjson": nd}).items] == ["p1", "p2"]


def test_invalid_utf8_does_not_crash():
    an = run_files({"p.json": b'{"resourceType":"Patient","id":"\xff"}'})
    assert an.items[0].rtype == "Patient"


def test_entries_without_resource_are_skipped():
    b = {"resourceType": "Bundle", "entry": [{"request": {"method": "DELETE"}},
                                             {"resource": pat("p1")}, "junk"]}
    an = run_files({"b.json": b})
    assert [i.where for i in an.items] == ["entry[1]"]


def test_bundle_without_entries():
    an = run_files({"b.json": {"resourceType": "Bundle", "type": "collection"}})
    assert not an.items and an.bundles == 1


def test_full_url_is_kept():
    b = bundle([pat("p1")], urls=["http://example.org/fhir/Patient/p1"])
    assert run_files({"b.json": b}).items[0].full_url == "http://example.org/fhir/Patient/p1"


def test_non_string_full_url_is_ignored():
    b = {"resourceType": "Bundle", "entry": [{"fullUrl": 5, "resource": pat("p1")}]}
    assert run_files({"b.json": b}).items[0].full_url == ""


def test_item_order_counts_up_across_files():
    an = run_files({"a.json": pat("p1"), "b.json": pat("p2")})
    assert [i.order for i in an.items] == [1, 2]


def test_bundle_numbers_count_up():
    an = run_files({"a.json": bundle([pat("p1")]), "b.json": bundle([pat("p2")])})
    assert [i.bundle for i in an.items] == [1, 2]


def test_urn_uuid_full_url_supplies_the_id():
    b = bundle([make_no_id()], urls=["urn:uuid:abc-123"])
    assert run_files({"b.json": b}).items[0].eid == "abc-123"


def make_no_id():
    p = pat("x")
    del p["id"]
    return p


def test_read_inputs_file(tmp_path):
    f = tmp_path / "a.json"
    f.write_text("{}", encoding="utf-8")
    assert read_inputs(f) == [("a.json", b"{}")]


def test_read_inputs_folder_sorted_and_filtered(tmp_path):
    for n in ("b.json", "a.ndjson", "c.txt", "D.JSON"):
        (tmp_path / n).write_text("{}", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "z.json").write_text("{}", encoding="utf-8")
    assert [n for n, _ in read_inputs(tmp_path)] == ["D.JSON", "a.ndjson", "b.json"]


def test_read_inputs_empty_folder(tmp_path):
    with pytest.raises(InputError):
        read_inputs(tmp_path)


def test_read_inputs_missing_path(tmp_path):
    with pytest.raises(InputError):
        read_inputs(tmp_path / "nope")


def test_load_uses_read_inputs(tmp_path):
    (tmp_path / "Patient.ndjson").write_text(json.dumps(pat("p1")) + "\n", encoding="utf-8")
    assert load(tmp_path).files == ["Patient.ndjson"]


def test_uppercase_ndjson_suffix_is_ndjson():
    out = load_inputs([("P.NDJSON", (json.dumps(pat("p1")) + "\n").encode())])
    assert out.items[0].where == "line 1"


def test_non_object_ndjson_line_is_ff004():
    an = run_files({"x.ndjson": ["[1,2]", "5"]})
    assert [i.rule for i in an.issues] == ["FF004", "FF004"]


def test_resource_in_bundle_must_be_object():
    b = {"resourceType": "Bundle", "entry": [{"resource": 5}]}
    assert [i.rule for i in run_files({"b.json": b}).issues] == ["FF004"]


def test_pretty_printed_ndjson_is_not_supported():
    pretty = json.dumps(obs(), indent=2)
    an = run_files({"Observation.ndjson": pretty})
    assert any(i.rule == "FF001" for i in an.issues)
