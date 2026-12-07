"""The command line."""

import csv
import io
import json

import pytest

from fhir_flat import __version__
from fhir_flat.cli import build_parser, main


def out(capsys):
    return capsys.readouterr().out


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0 and __version__ in out(capsys)


def test_no_command_is_an_error():
    with pytest.raises(SystemExit) as e:
        main([])
    assert e.value.code == 2


def test_rules_lists_sixteen(capsys):
    assert main(["rules"]) == 0
    lines = out(capsys).splitlines()
    assert len(lines) == 16 and lines[0].startswith("FF001  error")


def test_views_prints_the_builtin_toml(capsys):
    from fhir_flat.views import VIEWS_TOML

    assert main(["views"]) == 0
    assert out(capsys) == VIEWS_TOML


def test_check_exit_one_with_errors(example_copy, capsys):
    assert main(["check", str(example_copy)]) == 1
    rows = list(csv.DictReader(io.StringIO(out(capsys))))
    assert len(rows) == 48 and rows[0]["rule"] == "FF001"


def test_check_rule_filter(example_copy, capsys):
    main(["check", str(example_copy), "--rule", "ff005"])
    rows = list(csv.DictReader(io.StringIO(out(capsys))))
    assert len(rows) == 4 and {r["rule"] for r in rows} == {"FF005"}


def test_check_warnings_only_exits_zero(example_copy, capsys):
    assert main(["check", str(example_copy), "--rule", "FF015"]) == 0
    capsys.readouterr()


def test_check_to_file(example_copy, tmp_path):
    f = tmp_path / "i.csv"
    main(["check", str(example_copy), "-o", str(f)])
    assert f.read_text(encoding="utf-8").count("\n") == 49


def test_report_text(example_copy, capsys):
    assert main(["report", str(example_copy)]) == 0
    assert out(capsys).startswith(f"fhir-flat {__version__} report")


def test_report_json(example_copy, capsys):
    main(["report", str(example_copy), "--format", "json"])
    assert json.loads(out(capsys))["totals"]["issues"] == 48


def test_report_html(example_copy, tmp_path):
    f = tmp_path / "r.html"
    main(["report", str(example_copy), "--format", "html", "-o", str(f)])
    assert f.read_text(encoding="utf-8").startswith("<!doctype html>")


def test_flatten_one_view(example_copy, capsys):
    assert main(["flatten", str(example_copy), "--view", "practitioners"]) == 0
    rows = list(csv.DictReader(io.StringIO(out(capsys))))
    assert len(rows) == 6 and rows[0]["id"] == "pr1"


def test_flatten_unknown_view_is_an_error(example_copy, capsys):
    assert main(["flatten", str(example_copy), "--view", "nope"]) == 2
    assert "no view named" in capsys.readouterr().err


def test_flatten_needs_view_or_folder(example_copy, capsys):
    assert main(["flatten", str(example_copy)]) == 2
    capsys.readouterr()


def test_flatten_folder(example_copy, tmp_path):
    assert main(["flatten", str(example_copy), "-o", str(tmp_path / "t")]) == 0
    assert (tmp_path / "t" / "patients.csv").exists() and (tmp_path / "t" / "report.json").exists()


def test_completeness_csv(example_copy, capsys):
    assert main(["completeness", str(example_copy)]) == 0
    rows = list(csv.DictReader(io.StringIO(out(capsys))))
    assert rows[0]["view"] == "patients" and {"fill_rate", "distinct"} <= set(rows[0])


def test_drift_csv(example_copy, capsys):
    main(["drift", str(example_copy)])
    rows = list(csv.DictReader(io.StringIO(out(capsys))))
    assert [(r["path"], r["resources"]) for r in rows] == [
        ("Patient.favouriteColor", "3"), ("Observation.deviceNote", "2")]


def test_eval_prints_values(example_copy, capsys):
    assert main(["eval", str(example_copy / "Patient.ndjson"), "name.first().family"]) == 0
    rows = list(csv.DictReader(io.StringIO(out(capsys))))
    assert rows and all(r["resource"] == "Patient" for r in rows)


def test_eval_bad_path_exit_two(example_copy, capsys):
    assert main(["eval", str(example_copy), "a..b"]) == 2
    assert "error:" in capsys.readouterr().err


def test_missing_input_exit_two(tmp_path, capsys):
    assert main(["check", str(tmp_path / "nope")]) == 2
    assert "error:" in capsys.readouterr().err


def test_bad_views_file_exit_two(example_copy, tmp_path, capsys):
    f = tmp_path / "v.toml"
    f.write_text("nope [", encoding="utf-8")
    assert main(["check", str(example_copy), "--views", str(f)]) == 2
    capsys.readouterr()


def test_demo_inputs_only(tmp_path, capsys):
    assert main(["demo", str(tmp_path / "d"), "--inputs-only"]) == 0
    assert not (tmp_path / "d" / "out").exists()
    capsys.readouterr()


def test_demo_writes_outputs(demo_dir):
    assert (demo_dir / "out" / "report.html").exists() and (demo_dir / "views.toml").exists()


def test_custom_views_change_the_tables(example_copy, tmp_path, capsys):
    f = tmp_path / "v.toml"
    f.write_text('[view.small]\nresource = "Patient"\n[view.small.columns]\nid = "id"\n',
                 encoding="utf-8")
    assert main(["flatten", str(example_copy), "--views", str(f), "--view", "small"]) == 0
    assert out(capsys).splitlines()[0] == "id,source"


def test_module_entry_point(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path

    src = str(Path(__file__).resolve().parents[1] / "src")
    env = {**os.environ,
           "PYTHONPATH": os.pathsep.join(filter(None, [src, os.environ.get("PYTHONPATH")]))}
    r = subprocess.run([sys.executable, "-m", "fhir_flat", "rules"], capture_output=True,
                       text=True, check=False, env=env)
    assert r.returncode == 0 and "FF016" in r.stdout


def test_single_file_input(example_copy, capsys):
    assert main(["check", str(example_copy / "transaction.json")]) == 1
    assert out(capsys).count("FF005") == 1


@pytest.mark.parametrize("cmd", ["demo", "check", "report", "flatten", "completeness", "drift",
                                 "eval", "rules", "views"])
def test_every_command_is_registered(cmd):
    assert cmd in build_parser()._subparsers._group_actions[0].choices
