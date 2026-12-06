"""Command line: demo, check, report, flatten, completeness, drift, eval, rules, views."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from fhir_flat import __version__
from fhir_flat.analysis import Analysis, analyze_path
from fhir_flat.demo import write_demo
from fhir_flat.html_report import to_html
from fhir_flat.loader import InputError, load
from fhir_flat.paths import PathError, evaluate, text
from fhir_flat.reports import issues_rows, to_json, to_text
from fhir_flat.rules import RULES
from fhir_flat.util import to_csv
from fhir_flat.views import VIEWS_TOML, ViewError, load_views


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fhir-flat", description=__doc__)
    p.add_argument("--version", action="version", version=f"fhir-flat {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("path", help="a .json or .ndjson file, or a folder of them")
        sp.add_argument("--views", help="views TOML (default: the built-in views)")
        sp.add_argument("-o", "--output", help="write to this file instead of stdout")

    d = sub.add_parser("demo", help="write the synthetic inputs and every output")
    d.add_argument("folder")
    d.add_argument("--inputs-only", action="store_true")
    c = sub.add_parser("check", help="list findings as CSV, exit 1 if any error")
    common(c)
    c.add_argument("--rule", help="only this rule, such as FF005")
    r = sub.add_parser("report", help="the full report")
    common(r)
    r.add_argument("--format", choices=["text", "json", "html"], default="text")
    f = sub.add_parser("flatten", help="one view as CSV, or every view into a folder")
    common(f)
    f.add_argument("--view", help="view name; without it, -o must be a folder")
    sub.add_parser("completeness", help="fill rate per view and column as CSV").add_argument(
        "path")
    sub.add_parser("drift", help="schema drift as CSV").add_argument("path")
    e = sub.add_parser("eval", help="evaluate a path against every resource")
    e.add_argument("path")
    e.add_argument("expr")
    sub.add_parser("rules", help="list the rules")
    sub.add_parser("views", help="print the built-in views to edit")
    for name in ("completeness", "drift"):
        sub.choices[name].add_argument("--views")
    return p


def write_outputs(an: Analysis, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    files = {"report.txt": to_text(an), "report.json": to_json(an), "report.html": to_html(an),
             "issues.csv": to_csv(issues_rows(an)), "completeness.csv": to_csv(_comp(an)),
             "drift.csv": to_csv(_drift(an))}
    for name, table in an.tables.items():
        files[f"{name}.csv"] = to_csv(table)
    paths = []
    for name, body in files.items():
        p = out / name
        p.write_bytes(body.encode("utf-8"))
        paths.append(p)
    return paths


def _comp(an: Analysis) -> tuple[list[str], list[list[str]]]:
    head = ["view", "column", "rows", "filled", "fill_rate", "distinct", "top_values"]
    return head, [[c["view"], x["name"], str(c["rows"]), str(x["filled"]), f"{x['rate']:.4f}",
                   str(x["distinct"]), "; ".join(f"{v} ({n})" for v, n in x["top"])]
                  for c in an.completeness for x in c["columns"]]


def _drift(an: Analysis) -> tuple[list[str], list[list[str]]]:
    return (["view", "path", "resources", "first_file", "first_where"],
            [[d.view, d.path, str(d.count), d.file, d.where] for d in an.drift])


def _emit(body: str, output: str | None) -> None:
    if output:
        Path(output).write_bytes(body.encode("utf-8"))
    else:
        sys.stdout.write(body)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "demo":
            write_demo(args.folder)
            if not args.inputs_only:
                an = analyze_path(args.folder, load_views(Path(args.folder) / "views.toml"))
                write_outputs(an, Path(args.folder) / "out")
            print(f"wrote demo to {args.folder}")
            return 0
        if args.cmd == "rules":
            for r in RULES.values():
                print(f"{r.id}  {r.severity:<8} {r.title}")
            return 0
        if args.cmd == "views":
            sys.stdout.write(VIEWS_TOML)
            return 0
        if args.cmd == "eval":
            rows = []
            for it in load(args.path).items:
                for v, _ in evaluate(args.expr, it.resource):
                    rows.append([it.file, it.where, it.rtype, it.eid, text(v)])
            sys.stdout.write(to_csv((["file", "where", "resource", "id", "value"], rows)))
            return 0
        an = analyze_path(args.path, load_views(getattr(args, "views", None)))
        out = getattr(args, "output", None)
        if args.cmd == "report":
            body = {"text": to_text, "json": to_json, "html": to_html}[args.format](an)
            _emit(body, out)
            return 0
        if args.cmd == "flatten":
            if args.view:
                if args.view not in an.tables:
                    raise ViewError(f"no view named {args.view!r}; have {', '.join(an.tables)}")
                _emit(to_csv(an.tables[args.view]), out)
            elif out:
                write_outputs(an, Path(out))
            else:
                raise ViewError("give --view NAME, or -o FOLDER to write every table")
            return 0
        if args.cmd == "completeness":
            sys.stdout.write(to_csv(_comp(an)))
            return 0
        if args.cmd == "drift":
            sys.stdout.write(to_csv(_drift(an)))
            return 0
        head, rows = issues_rows(an)
        if args.rule:
            rows = [r for r in rows if r[4] == args.rule.upper()]
        _emit(to_csv((head, rows)), out)
        return 1 if any(r[5] == "error" for r in rows) else 0
    except (InputError, ViewError, PathError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
