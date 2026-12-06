"""Completeness: fill rate, distinct values and top values per column, top codes by system."""

from __future__ import annotations

from collections import Counter
from typing import Any

from fhir_flat.model import Item
from fhir_flat.util import Table
from fhir_flat.views import View

TOP = 3


def _codings(node: Any):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "contained":
                continue
            if k == "coding" and isinstance(v, list):
                for c in v:
                    if isinstance(c, dict) and isinstance(c.get("code"), str):
                        yield c
            else:
                yield from _codings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _codings(v)


def completeness(views: dict[str, View], tables: dict[str, Table], items: list[Item]
                 ) -> list[dict[str, Any]]:
    out = []
    for view in views.values():
        head, rows = tables[view.name]
        cols = []
        for i, name in enumerate(head[:-1]):
            vals = [r[i] for r in rows if r[i] != ""]
            freq = Counter(vals)
            top = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP]
            cols.append({"name": name, "filled": len(vals),
                         "rate": round(len(vals) / len(rows), 4) if rows else 0.0,
                         "distinct": len(freq), "top": [[v, n] for v, n in top]})
        count: Counter[tuple[str, str]] = Counter()
        shown: dict[tuple[str, str], str] = {}
        for it in items:
            if it.rtype == view.resource:
                for c in _codings(it.resource):
                    key = (c.get("system") or "(no system)", c["code"])
                    count[key] += 1
                    shown.setdefault(key, c.get("display") if isinstance(c.get("display"), str)
                                     else "")
        per_system: Counter[str] = Counter()
        for (s, _), n in count.items():
            per_system[s] += n
        codes = []
        for s in sorted(per_system, key=lambda s: (-per_system[s], s)):
            best = sorted((kv for kv in count.items() if kv[0][0] == s),
                          key=lambda kv: (-kv[1], kv[0][1]))[:TOP]
            codes += [{"system": s, "code": k[1], "display": shown[k], "count": n}
                      for k, n in best]
        out.append({"view": view.name, "resource": view.resource, "rows": len(rows),
                    "columns": cols, "codes": codes})
    return out
