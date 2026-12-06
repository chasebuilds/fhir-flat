"""Reference resolution."""

import pytest
from helpers import bundle, enc, make, obs, pat, prac, run, run_files

from fhir_flat.loader import load_inputs
from fhir_flat.model import Item
from fhir_flat.refs import Resolver, iter_refs, parse_literal


@pytest.mark.parametrize("ref,want", [
    ("Patient/p1", ("Patient", "p1")),
    ("Patient/p1/_history/3", ("Patient", "p1")),
    ("http://example.org/fhir/Patient/p1", ("Patient", "p1")),
    ("http://example.org/fhir/Patient/p1/_history/9", ("Patient", "p1")),
    ("Patient/p1?x=1", ("Patient", "p1")), ("Patient/p1#frag", ("Patient", "p1")),
    ("/Patient/p1", ("Patient", "p1")), ("a/b/c/Patient/p1", ("Patient", "p1")),
    ("p1", None), ("", None), ("/", None), ("Patient", None), ("Patient/", None)])
def test_parse_literal(ref, want):
    assert parse_literal(ref) == want


def _resolver(*resources):
    out = load_inputs([("t.json", __import__("json").dumps(bundle(list(resources))).encode())])
    return Resolver(out.items), out.items


@pytest.mark.parametrize("ref,ok", [
    ("Patient/p1", True), ("Patient/p2", False), ("Practitioner/p1", False),
    ("http://example.org/fhir/Patient/p1", True), ("Patient/p1/_history/2", True),
    ("patient/p1", False), ("", False), ("  Patient/p1  ", True), ("Patient", False)])
def test_resolve_literals(ref, ok):
    r, items = _resolver(pat("p1"))
    assert (r.resolve(ref, items[0]) is not None) is ok


def test_resolve_returns_type_and_id():
    r, items = _resolver(pat("p1"))
    assert r.resolve("Patient/p1", items[0]) == ("Patient", "p1")


def test_resolve_across_files():
    an = run_files({"a.json": enc("e1", "p1"), "b.json": pat("p1")})
    assert not an.issues


def test_contained_reference_resolves():
    m = make(obs(), contained=[prac("c1")], performer=[{"reference": "#c1"}])
    assert not run([pat(), m]).issues


def test_contained_reference_missing_is_ff005():
    m = make(obs(), performer=[{"reference": "#c1"}])
    assert [i.rule for i in run([pat(), m]).issues] == ["FF005"]


def test_hash_alone_means_the_containing_resource():
    r, items = _resolver(pat("p1"))
    assert r.resolve("#", items[0]) == ("Patient", "p1")


def test_hash_alone_without_id_does_not_resolve():
    p = pat("p1")
    del p["id"]
    r, items = _resolver(p)
    assert r.resolve("#", items[0]) is None


def test_urn_uuid_resolves_inside_its_bundle():
    p = pat()
    del p["id"]
    e = enc("e1")
    e["subject"] = {"reference": "urn:uuid:11"}
    b = bundle([p, e], urls=["urn:uuid:11", None])
    an = run_files({"b.json": b})
    assert not an.issues


def test_urn_uuid_does_not_resolve_across_bundles():
    p = pat()
    del p["id"]
    e = enc("e1")
    e["subject"] = {"reference": "urn:uuid:11"}
    an = run_files({"a.json": bundle([p], urls=["urn:uuid:11"]), "b.json": bundle([e])})
    assert [i.rule for i in an.issues] == ["FF005"]


def test_urn_uuid_unknown_is_ff005():
    e = enc("e1")
    e["subject"] = {"reference": "urn:uuid:nope"}
    assert [i.rule for i in run([e]).issues] == ["FF005"]


def test_urn_oid_is_looked_up_the_same_way():
    r, items = _resolver(pat("p1"))
    assert r.resolve("urn:oid:1.2.3", items[0]) is None


def test_absolute_full_url_entries_resolve_by_type_and_id():
    b = bundle([pat("p1"), enc("e1", "p1")], urls=["http://example.org/fhir/Patient/p1", None])
    assert not run_files({"b.json": b}).issues


def test_target_returns_the_item():
    r, items = _resolver(pat("p1"), enc("e1"))
    assert r.target("Patient/p1", items[1]) is items[0]
    assert r.target("Patient/zz", items[1]) is None


def test_first_resource_wins_on_duplicate_ids():
    r, items = _resolver(pat("p1"), pat("p1"))
    assert r.target("Patient/p1", items[0]) is items[0]


def test_item_without_type_is_not_indexed():
    r = Resolver([Item({"id": "x"}, "f.json")])
    assert r.index == {}


def test_iter_refs_finds_nested_references_with_pointers():
    doc = {"subject": {"reference": "Patient/p1"},
           "performer": [{"reference": "Practitioner/a"}, {"display": "x"}],
           "note": {"reference": 5}}
    assert list(iter_refs(doc)) == [("Patient/p1", ("subject", "reference")),
                                    ("Practitioner/a", ("performer", 0, "reference"))]


def test_iter_refs_on_scalars():
    assert list(iter_refs("x")) == [] and list(iter_refs(None)) == []


@pytest.mark.parametrize("ref", ["Patient/p9", "Patient/", "nonsense", "http://x.org/a"])
def test_unresolvable_forms_are_ff005(ref):
    e = enc("e1")
    e["subject"] = {"reference": ref}
    assert [i.rule for i in run([e]).issues] == ["FF005"]


def test_logical_references_without_reference_are_not_checked():
    o = make(obs(), performer=[{"identifier": {"value": "x"}, "display": "Someone"}])
    assert not run([pat(), o]).issues
