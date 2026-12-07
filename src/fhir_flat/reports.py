"""Text and JSON reports, plus the issue table."""

from __future__ import annotations

from fhir_flat import __version__
from fhir_flat.analysis import Analysis
from fhir_flat.rules import RULES
from fhir_flat.util import Table, dump_json, num

NOTE = ("Synthetic data only. Built from general knowledge of FHIR R4, not a certified or "
        "conformance-tested validator.")


def issues_rows(an: Analysis) -> Table:
    head = ["file", "where", "resource", "id", "rule", "severity", "path", "text"]
    return head, [[i.file, i.where, i.rtype, i.rid, i.rule, i.severity, i.path, i.text]
                  for i in an.issues]


def to_text(an: Analysis) -> str:
    t = an.totals
    types = ", ".join(f"{k} {v}" for k, v in sorted(an.type_counts.items()))
    lines = [
        f"fhir-flat {__version__} report",
        f"{t['files']} files, {t['bundles']} bundles, {num(t['resources'])} resources",
        f"{num(t['flattened'])} rows in {len(an.views)} views: "
        + ", ".join(f"{k} {len(v[1])}" for k, v in an.tables.items()),
        f"{t['issues']} issues ({t['errors']} error, {t['warnings']} warning) in "
        f"{t['flagged']} resources; {t['clean']} resources clean"
        + (f", {t['unchecked']} not checked" if t["unchecked"] else ""),
        f"resource types: {types}",
        "",
        "rule   sev      count  title",
    ]
    for r in RULES.values():
        lines.append(f"{r.id}  {r.severity:<8} {an.rule_counts[r.id]:>5}  {r.title}")
    lines += ["", "schema drift"]
    lines += [f"  {d.path}: {d.count} (view {d.view})" for d in an.drift] or ["  none"]
    lines += ["", "completeness (fill rate of the emptiest column per view)"]
    for c in an.completeness:
        low = min(c["columns"], key=lambda x: (x["rate"], x["name"]))
        lines.append(f"  {c['view']}: {c['rows']} rows, emptiest {low['name']} "
                     f"{low['rate']:.0%}")
    lines += ["", NOTE]
    return "\n".join(lines) + "\n"


def to_json(an: Analysis) -> str:
    return dump_json({
        "version": __version__,
        "note": NOTE,
        "totals": an.totals,
        "resource_types": dict(sorted(an.type_counts.items())),
        "rules": {r.id: {"severity": r.severity, "title": r.title, "count": an.rule_counts[r.id]}
                  for r in RULES.values()},
        "views": {k: {"resource": an.views[k].resource, "rows": len(v[1]),
                      "columns": v[0][:-1]} for k, v in an.tables.items()},
        "drift": [{"view": d.view, "path": d.path, "count": d.count} for d in an.drift],
        "completeness": an.completeness,
        "issues": [{"file": i.file, "where": i.where, "resource": i.rtype, "id": i.rid,
                    "rule": i.rule, "severity": i.severity, "path": i.path, "text": i.text}
                   for i in an.issues],
    })
