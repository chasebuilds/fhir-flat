"""Turn resources into one tidy table per view."""

from __future__ import annotations

from fhir_flat.model import Item
from fhir_flat.paths import evaluate, text
from fhir_flat.refs import Resolver
from fhir_flat.util import Table, is_blank
from fhir_flat.views import Column, View


def source_of(it: Item) -> str:
    return f"{it.file}#{it.where}" if it.where else it.file


def cell(col: Column, it: Item, resolver: Resolver) -> str:
    nodes = evaluate(col.path, it.resource)
    if col.ref:
        out: list[str] = []
        for v, _ in nodes:
            if isinstance(v, dict) and isinstance(v.get("reference"), str):
                got = resolver.resolve(v["reference"], it)
                if got and got[0] == col.ref and got[1] not in out:
                    out.append(got[1])
        return ";".join(out)
    s = ";".join(text(v) for v, _ in nodes if not is_blank(v))
    return s or (it.eid if col.path == "id" else "")


def build_tables(items: list[Item], views: dict[str, View], resolver: Resolver
                 ) -> dict[str, Table]:
    tables: dict[str, Table] = {}
    for view in views.values():
        head = [c.name for c in view.columns] + ["source"]
        rows = [[cell(c, it, resolver) for c in view.columns] + [source_of(it)]
                for it in items if it.rtype == view.resource]
        tables[view.name] = (head, rows)
    return tables
