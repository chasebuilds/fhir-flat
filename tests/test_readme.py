"""README claims are backed by real output: demo numbers, hand-worked examples, links, counts."""

import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import bundle, enc, obs, pat, rules, run, run_files

from fhir_flat.paths import values
from fhir_flat.reports import to_text
from fhir_flat.rules import RULES

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
FLAT = " ".join(README.split())
PREFIXES = ("https://github.com/chasebuilds/", "https://img.shields.io/",
            "https://chasebuilds.github.io/", "http://example.org/")


def rows(an, view):
    head, data = an.tables[view]
    return [dict(zip(head, r, strict=True)) for r in data]


def test_first_line():
    assert README.splitlines()[0] == "# fhir-flat"


def test_badge_line_is_second_block():
    badge = README.split("\n\n")[1]
    assert badge.startswith("[![ci](https://github.com/chasebuilds/fhir-flat/actions/workflows/"
                            "ci.yml/badge.svg)](https://github.com/chasebuilds/fhir-flat/actions)")
    assert "python-3.11%2B-blue" in badge and "license-MIT-green" in badge


def test_top_section_order():
    order = ["**Who it's for:**", "**All data in this repository is synthetic.**", "**Scope.**",
             "![Overview of the fhir-flat report, light theme](docs/overview-light.png)",
             "![Resource viewer with the flagged element highlighted, dark theme]"
             "(docs/viewer-dark.png)",
             "[Live example report](https://chasebuilds.github.io/fhir-flat/example-report.html)",
             "## What it answers"]
    at_ = [README.index(s) for s in order]
    assert at_ == sorted(at_)


def test_who_its_for_names_the_audience():
    who = README.split("**Who it's for:**")[1].split("\n\n")[0].lower()
    assert "analysts" in who and "integration engineers" in who and "health data teams" in who


def test_scope_says_r4_style_not_certified_no_us_core():
    scope = " ".join(README.split("**Scope.**")[1].split("\n\n")[0].split())
    assert '"FHIR R4-style"' in scope and "general knowledge" in scope
    assert "not a validator certified" in scope and "no US Core conformance claims" in scope


@pytest.mark.parametrize("heading", [
    "## What it answers", "## Quickstart", "## Input", "## Path syntax", "## Views file",
    "## Rules", "## Hand-worked examples", "## Sample output", "## Development",
    "## Honest limits", "## License"])
def test_sections_present(heading):
    assert f"\n{heading}\n" in README


@pytest.mark.parametrize("name", ["hl7-lint", "readmit-lab"])
def test_related_line_links_sibling_repos(name):
    assert f"[{name}](https://github.com/chasebuilds/{name})" in FLAT
    assert "- Related: " in README


@pytest.mark.parametrize("png", ["docs/overview-light.png", "docs/viewer-dark.png"])
def test_screenshots_exist_and_are_real_images(png):
    data = (ROOT / png).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 50_000


def test_only_the_two_documented_screenshots_exist():
    assert sorted(p.name for p in (ROOT / "docs").glob("*.png")) == \
        ["overview-light.png", "viewer-dark.png"]


def test_every_url_is_allowlisted():
    for url in re.findall(r"https?://[^\s)\]>\"'`]+", README):
        assert url.startswith(PREFIXES), url


def test_what_it_answers_has_four_to_six_questions():
    sec = README.split("## What it answers")[1].split("\n\n- Stdlib")[0]
    questions = [ln for ln in sec.splitlines() if ln.startswith("- ") and "?" in ln]
    assert 4 <= len(questions) <= 6


def test_quickstart_commands_are_real():
    from fhir_flat.cli import build_parser

    block = README.split("## Quickstart")[1].split("```text\n")[1].split("```")[0]
    cmds = [ln for ln in block.splitlines() if ln.startswith("fhir-flat ")]
    assert len(cmds) == 11
    for ln in cmds:
        build_parser().parse_args(shlex.split(ln)[1:])


# What it answers: every number comes from the committed demo.
def test_answer_cleanliness(demo_an):
    t = demo_an.totals
    assert "(7 files: 2 bundles, 4 NDJSON files and 1 truncated JSON file)" in FLAT
    assert f"{t['resources']} resources in {t['files']} files hold {t['flattened']} flattenable " \
           f"rows (2 have an unknown type)" in FLAT
    assert f"{t['clean']} resources are clean and {t['flagged']} carry at least one finding" in FLAT
    assert f"{t['issues']} findings ({t['errors']} error, {t['warnings']} warning)" in FLAT
    assert demo_an.type_counts["(unknown)"] == 2 and t["bundles"] == 2


def test_answer_references(demo_an):
    enc_rows, obs_rows = rows(demo_an, "encounters"), rows(demo_an, "observations")
    assert demo_an.rule_counts["FF005"] == 4 and "4 references dangle" in FLAT
    n_enc = sum(1 for r in enc_rows if r["patient_id"])
    assert f"{n_enc} of {len(enc_rows)} encounters resolve to a patient" in FLAT
    n_pat = sum(1 for r in obs_rows if r["patient_id"])
    n_e = sum(1 for r in obs_rows if r["encounter_id"])
    assert f"{n_e} of {len(obs_rows)} observations resolve to a patient and {n_pat} to an" in FLAT
    texts = " ".join(i.text for i in demo_an.issues if i.rule == "FF005")
    assert "urn:uuid:" in texts and "Patient/p999" in texts and "Encounter/e9999" in texts
    assert "Practitioner/pr99" in texts


def test_answer_dates(demo_an):
    c = demo_an.rule_counts
    assert f"{c['FF007']} are the wrong shape and {c['FF008']} cannot exist" in FLAT
    assert f"{c['FF012']} encounters end before they start" in FLAT
    assert f"{c['FF013']} observations are dated before the patient was born" in FLAT
    assert f"{c['FF014']} encounters start after the patient died" in FLAT


def test_answer_completeness(demo_an):
    pats, obs_rows = rows(demo_an, "patients"), rows(demo_an, "observations")
    assert f"Of {len(pats)} patient rows {sum(1 for p in pats if p['birth_date'])} have a birth " \
           f"date and {sum(1 for p in pats if p['mrn'])} an MRN" in FLAT
    eth = sum(1 for p in pats if p["ethnicity"])
    assert f"the ethnicity extension fills {eth} ({eth / len(pats):.0%})" in FLAT
    nums = sum(1 for o in obs_rows if o["value_number"])
    strs = sum(1 for o in obs_rows if o["value_string"])
    assert f"Of {len(obs_rows)} observations {nums} carry a number and {strs} a string" in FLAT
    assert not any(o["value_code"] for o in obs_rows)


def test_answer_drift(demo_an):
    assert [(d.path, d.count) for d in demo_an.drift] == [
        ("Patient.favouriteColor", 3), ("Observation.deviceNote", 2)]
    assert "`Patient.favouriteColor` in 3 resources and `Observation.deviceNote` in 2" in FLAT
    assert "2 paths appear" in FLAT


def test_answer_results(demo_an):
    nums = [o for o in rows(demo_an, "observations") if o["value_number"]]
    flagged = [o for o in nums if o["interpretation"] in ("H", "L")]
    names: dict[str, int] = {}
    for o in flagged:
        names[o["display"]] = names.get(o["display"], 0) + 1
    top = max(names, key=lambda k: (names[k], k))
    assert f"{len(nums)} observations are numeric; senders flagged {len(flagged)} of them high " \
           f"or low" in FLAT
    total = sum(1 for o in nums if o["display"] == top)
    assert top == "Sodium" and f"sodium is flagged most often ({names[top]} results, of " \
        f"{total} sodium results)" in FLAT


# Hand-worked examples.
def test_path_examples():
    p = pat(identifier=[{"system": "http://other", "value": "X"},
                        {"system": "http://example.org/fhir/mrn", "value": "TM100017"}])
    path = "identifier.where(system='http://example.org/fhir/mrn').first().value"
    assert values(path, p) == ["TM100017"]
    assert f"`{path}`" in FLAT and "`value[x].unit`" in FLAT
    assert values("value[x].unit", obs()) == ["mg"]


def test_date_examples():
    assert rules([pat(birthDate="03/14/1985")]) == ["FF007"]
    assert rules([pat(birthDate="1990-02-30")]) == ["FF008"]
    assert "`03/14/1985` is `FF007`" in FLAT and "`1990-02-30` is `FF008`" in FLAT


def test_zone_example():
    assert rules([pat(), obs(issued="2026-01-01T10:00:00")]) == ["FF007"]
    assert "`2026-01-01T10:00:00` is `FF007` as an instant" in FLAT


def test_urn_example():
    p = pat()
    del p["id"]
    e = enc("e1")
    e["subject"] = {"reference": "urn:uuid:11"}
    same = run_files({"b.json": bundle([p, e], "transaction", ["urn:uuid:11", None])})
    other = run_files({"a.json": bundle([p], "transaction", ["urn:uuid:11"]),
                       "b.json": bundle([e])})
    assert not same.issues and [i.rule for i in other.issues] == ["FF005"]
    assert "resolves only inside the bundle that holds its full URL" in FLAT


def test_period_example():
    an = run([pat(), enc(period={"start": "2026-01-02T00:00:00Z", "end": "2026-01-01T00:00:00Z"})])
    assert [(i.rule, i.path) for i in an.issues] == [("FF012", "Encounter.period.end")]
    assert "one `FF012` finding on `period.end`" in FLAT


def test_drift_example():
    an = run([pat(f"p{i}", favouriteColor="x") for i in range(3)])
    assert [i.rule for i in an.issues] == ["FF015"] and "3 resources" in an.issues[0].text
    assert "one `FF015` finding that says 3 resources" in FLAT


def test_sample_block_matches_the_real_report(demo_an):
    block = README.split("<!-- sample-start -->")[1].split("<!-- sample-end -->")[0]
    body = block.strip().removeprefix("```text").removesuffix("```").strip("\n")
    assert body.splitlines() == to_text(demo_an).splitlines()[:10]


@pytest.mark.parametrize("rule", list(RULES))
def test_rule_table_lists_every_rule(rule):
    r = RULES[rule]
    assert f"| {r.id} | {r.severity} | {r.title} |" in README


def test_views_block_matches_the_builtin_views():
    from fhir_flat.views import VIEWS_TOML

    block = README.split("## Views file")[1].split("```toml\n")[1].split("```")[0]
    assert block == VIEWS_TOML


@pytest.mark.parametrize("step", ["a.b.c", "a[2]", "value[x]", "first()", "last()", "count()",
                                  "exists()", "empty()", "where(system='u')", "extension('url')"])
def test_path_table_steps_compile(step):
    from fhir_flat.paths import compile_path

    assert f"`{step}`" in README or step.split("(")[0] in README
    compile_path(step.replace("a[2]", "a[2]"))


def test_test_count_claim_is_honest():
    m = re.search(r"The suite has (\d[\d,]*) tests", README)
    assert m
    claimed = int(m.group(1).replace(",", ""))
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"], cwd=ROOT,
                       capture_output=True, text=True, check=False)
    found = re.search(r"(\d+) tests? collected", r.stdout)
    assert found and int(found.group(1)) >= claimed >= 500
