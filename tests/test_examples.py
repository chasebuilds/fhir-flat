"""The committed examples are exactly what the generator writes, byte for byte."""

import csv
import json
from pathlib import Path

import pytest

from fhir_flat.cli import main

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "demo"
COMMITTED = sorted(p.relative_to(EX).as_posix() for p in EX.rglob("*") if p.is_file())
VIEWS = ("conditions", "encounters", "medication_requests", "observations", "organizations",
         "patients", "practitioners")


def test_expected_files_are_committed():
    assert COMMITTED == sorted([
        "Condition.ndjson", "Encounter.ndjson", "Observation.ndjson", "Patient.ndjson",
        "clinic.json", "transaction.json", "truncated.json", "views.toml",
        *(f"out/{n}" for n in ("completeness.csv", "drift.csv", "issues.csv", "report.html",
                               "report.json", "report.txt", *(f"{v}.csv" for v in VIEWS)))])


@pytest.fixture(scope="module")
def fresh(tmp_path_factory):
    d = tmp_path_factory.mktemp("fresh") / "demo"
    assert main(["demo", str(d)]) == 0
    return d


@pytest.mark.parametrize("name", COMMITTED)
def test_committed_file_matches_regenerated_bytes(fresh, name):
    assert (EX / name).read_bytes() == (fresh / name).read_bytes()


def test_docs_report_is_the_demo_report():
    assert (ROOT / "docs" / "example-report.html").read_bytes() == \
        (EX / "out" / "report.html").read_bytes()


def test_report_json_parses():
    data = json.loads((EX / "out" / "report.json").read_text(encoding="utf-8"))
    assert data["totals"]["resources"] == 390 and data["rules"]["FF005"]["count"] == 4


@pytest.mark.parametrize("name", COMMITTED)
def test_no_carriage_returns_in_committed_files(name):
    assert b"\r" not in (EX / name).read_bytes()


def test_gitattributes_forces_lf_for_everything_text():
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "* text=auto eol=lf" in attrs and "*.png binary" in attrs
    assert "ndjson" not in attrs.replace("*.ndjson text eol=lf", "")


def test_ndjson_is_marked_as_lf_text():
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "*.ndjson text eol=lf" in attrs and "*.csv text eol=lf" in attrs


@pytest.mark.parametrize("view,rows", [("patients", 42), ("encounters", 74),
                                       ("observations", 208), ("conditions", 30),
                                       ("medication_requests", 25), ("practitioners", 6),
                                       ("organizations", 3)])
def test_committed_view_csv_row_counts(view, rows):
    with (EX / "out" / f"{view}.csv").open(encoding="utf-8", newline="") as fh:
        assert len(list(csv.DictReader(fh))) == rows


def test_issues_csv_has_one_row_per_finding():
    with (EX / "out" / "issues.csv").open(encoding="utf-8", newline="") as fh:
        assert len(list(csv.DictReader(fh))) == 48


def test_example_copy_checks_with_the_cli(example_copy, capsys):
    assert main(["check", str(example_copy)]) == 1
    assert capsys.readouterr().out.count("\n") == 49


def test_example_copy_uses_its_own_views(example_copy, capsys):
    assert main(["check", str(example_copy), "--views", str(example_copy / "views.toml"),
                 "--rule", "FF015"]) == 0
    assert capsys.readouterr().out.count("\n") == 3


def test_committed_files_have_no_trailing_spaces_in_csv():
    for v in VIEWS:
        for line in (EX / "out" / f"{v}.csv").read_text(encoding="utf-8").splitlines():
            assert line == line.rstrip()
