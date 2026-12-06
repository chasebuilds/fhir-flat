"""View definitions: the built-in set, the loader and its errors."""

import pytest

from fhir_flat.model import SUPPORTED
from fhir_flat.views import (
    DEFAULT_IGNORE,
    VIEWS_TOML,
    Column,
    ViewError,
    builtin_views,
    load_views,
    parse_views,
)

MIN = """[view.v]
resource = "Patient"
[view.v.columns]
id = "id"
"""


def test_builtin_has_one_view_per_supported_resource():
    views = builtin_views()
    assert sorted(v.resource for v in views.values()) == sorted(SUPPORTED)


@pytest.mark.parametrize("name", ["patients", "encounters", "observations", "conditions",
                                  "medication_requests", "practitioners", "organizations"])
def test_builtin_view_names(name):
    assert name in builtin_views()


@pytest.mark.parametrize("name,col", [
    ("patients", "mrn"), ("patients", "managing_org"), ("encounters", "patient_id"),
    ("observations", "value_unit"), ("observations", "encounter_id"),
    ("conditions", "clinical_status"), ("medication_requests", "requester_id"),
    ("practitioners", "practitioner_no"), ("organizations", "part_of")])
def test_builtin_columns_exist(name, col):
    assert col in [c.name for c in builtin_views()[name].columns]


def test_reference_columns_carry_their_target_type():
    cols = {c.name: c for c in builtin_views()["encounters"].columns}
    assert cols["patient_id"].ref == "Patient" and cols["provider_id"].ref == "Organization"
    assert cols["start"].ref is None


def test_required_paths_follow_the_brief():
    obs = builtin_views()["observations"]
    assert obs.required == ("status", "code", "subject")


def test_defaults_are_ignored_for_drift():
    v = parse_views(MIN)["v"]
    for k in DEFAULT_IGNORE:
        assert v.knows(k)


def test_mapped_top_level_elements_are_known_and_others_are_not():
    v = parse_views(MIN)["v"]
    assert v.knows("id") and not v.knows("gender")


def test_choice_elements_make_every_variant_known():
    text = MIN + 'dec = "deceased[x]"\n'
    v = parse_views(text)["v"]
    assert v.knows("deceasedBoolean") and v.knows("deceasedDateTime")
    assert not v.knows("deceased") and not v.knows("deceasedxyz")


def test_extension_column_makes_extension_known():
    v = parse_views(MIN + 'e = "extension(\'u\').valueString"\n')["v"]
    assert v.knows("extension")


def test_extra_ignore_is_added_to_the_defaults():
    text = MIN.replace('resource = "Patient"', 'resource = "Patient"' + chr(10)
                       + 'ignore = ["foo"]')
    v = parse_views(text)["v"]
    assert v.knows("foo") and v.knows("meta")


def test_dates_and_codes_paths_count_as_mapped():
    text = MIN.replace('[view.v.columns]', '[view.v.dates]\nbirthDate = "date"\n'
                       '[view.v.codes]\ngender = ["male"]\n[view.v.columns]')
    v = parse_views(text)["v"]
    assert v.knows("birthDate") and v.knows("gender")


def test_column_forms():
    text = MIN + 'p = { path = "subject", ref = "Patient" }\nq = { path = "x" }\n'
    cols = parse_views(text)["v"].columns
    assert cols[1] == Column("p", "subject", "Patient") and cols[2] == Column("q", "x", None)


def test_columns_keep_file_order():
    text = MIN + 'zeta = "a"\nalpha = "b"\n'
    assert [c.name for c in parse_views(text)["v"].columns] == ["id", "zeta", "alpha"]


@pytest.mark.parametrize("text,fragment", [
    ("not toml [", "not valid TOML"),
    ("x = 1", "no [view.NAME]"),
    ("[view]\n", "no [view.NAME]"),
    ('[view.v]\nresource = "Patient"\n', "[columns]"),
    ('[view.v]\nresource = "Nope"\n[view.v.columns]\nid="id"\n', "resource must be"),
    ('[view.v]\n[view.v.columns]\nid="id"\n', "resource must be"),
    ('[view."bad name"]\nresource = "Patient"\n[view."bad name".columns]\nid="id"\n', "view name"),
    (MIN + 'source = "id"\n', "bad column name"),
    (MIN + '"a b" = "id"\n', "bad column name"),
    (MIN + 'x = 5\n', "path string"),
    (MIN + 'x = { ref = "Patient" }\n', "path string"),
    (MIN + 'x = { path = "a", other = 1 }\n', "path string"),
    (MIN + 'x = { path = "a", ref = "Nope" }\n', "ref must be"),
    (MIN + 'x = "a..b"\n', "empty step"),
    (MIN + 'x = "first()"\n', "must start"),
    (MIN + 'x = ""\n', "empty"),
    ('[view.v]\nresource = "Patient"\nbogus = 1\n[view.v.columns]\nid="id"\n', "unknown key"),
    ('[view.v]\nresource = "Patient"\nrequired = "name"\n[view.v.columns]\nid="id"\n',
     "list of text"),
    ('[view.v]\nresource = "Patient"\nrequired = ["a..b"]\n[view.v.columns]\nid="id"\n', "empty"),
    ('[view.v]\nresource = "Patient"\nignore = [1]\n[view.v.columns]\nid="id"\n', "list of text"),
    (MIN.replace("[view.v.columns]", '[view.v.dates]\nbirthDate = "time"\n[view.v.columns]'),
     "kind must be"),
    (MIN.replace("[view.v.columns]", '[view.v.codes]\ngender = "male"\n[view.v.columns]'),
     "list of text"),
    ('view = 5\n', "no [view.NAME]"),
    ('[view.v]\nresource = "Patient"\ncolumns = 5\n', "[columns]"),
])
def test_view_errors(text, fragment):
    with pytest.raises(ViewError) as e:
        parse_views(text)
    assert fragment in str(e.value)


def test_load_views_default_is_builtin():
    assert load_views() == builtin_views()


def test_load_views_from_file(tmp_path):
    f = tmp_path / "v.toml"
    f.write_text(MIN, encoding="utf-8")
    assert list(load_views(f)) == ["v"]


def test_load_views_accepts_a_bom(tmp_path):
    f = tmp_path / "v.toml"
    f.write_bytes(b"\xef\xbb\xbf" + MIN.encode("utf-8"))
    assert list(load_views(f)) == ["v"]


def test_load_views_missing_file(tmp_path):
    with pytest.raises(ViewError):
        load_views(tmp_path / "nope.toml")


def test_builtin_text_round_trips():
    assert parse_views(VIEWS_TOML).keys() == builtin_views().keys()


@pytest.mark.parametrize("name", sorted(builtin_views()))
def test_every_builtin_view_has_an_id_column_and_required_paths(name):
    v = builtin_views()[name]
    assert "id" in [c.name for c in v.columns]
    assert v.required
