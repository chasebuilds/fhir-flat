"""Run everything once and keep the results together."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fhir_flat.checks import Drift, check_items
from fhir_flat.complete import completeness
from fhir_flat.flatten import build_tables
from fhir_flat.loader import Loaded, load
from fhir_flat.model import KNOWN_TYPES, SUPPORTED, Issue, Item
from fhir_flat.refs import Resolver
from fhir_flat.rules import RULES
from fhir_flat.util import Table
from fhir_flat.views import View, builtin_views


@dataclass
class Analysis:
    files: list[str]
    bundles: int
    items: list[Item]
    views: dict[str, View]
    issues: list[Issue]
    drift: list[Drift]
    tables: dict[str, Table]
    completeness: list[dict[str, Any]]
    type_counts: Counter[str] = field(default_factory=Counter)
    by_key: dict[tuple[str, str], list[Issue]] = field(default_factory=dict)
    item_by_key: dict[tuple[str, str], Item] = field(default_factory=dict)
    rule_counts: Counter[str] = field(default_factory=Counter)

    @property
    def totals(self) -> dict[str, int]:
        # A resource counts as flagged when a finding names it or it carries a drift path
        # (FF015 is reported once per path, so the other carriers have no finding of their own).
        keys = {k for k in self.by_key if k in self.item_by_key}
        keys.update(k for d in self.drift for k in d.keys)
        flagged = len(keys)
        clean = sum(1 for i in self.items if i.rtype in SUPPORTED and i.key not in keys)
        errors = sum(1 for i in self.issues if i.severity == "error")
        return {
            "files": len(self.files), "bundles": self.bundles, "resources": len(self.items),
            "flattened": sum(len(t[1]) for t in self.tables.values()),
            "skipped": sum(1 for i in self.items if i.rtype in KNOWN_TYPES
                           and i.rtype not in SUPPORTED and i.rtype != "Bundle"),
            "issues": len(self.issues), "errors": errors, "warnings": len(self.issues) - errors,
            "flagged": flagged, "clean": clean,
            "unchecked": len(self.items) - flagged - clean,
        }


def analyze_loaded(loaded: Loaded, views: dict[str, View] | None = None) -> Analysis:
    views = views if views is not None else builtin_views()
    resolver = Resolver(loaded.items)
    found, drift = check_items(loaded.items, views, resolver)
    issues = sorted(loaded.issues + found, key=lambda i: i.rule)
    tables = build_tables(loaded.items, views, resolver)
    an = Analysis(loaded.files, loaded.bundles, loaded.items, views, issues, drift, tables,
                  completeness(views, tables, loaded.items))
    for it in loaded.items:
        an.type_counts[it.rtype if it.rtype in KNOWN_TYPES else "(unknown)"] += 1
        an.item_by_key.setdefault(it.key, it)
    for i in issues:
        an.by_key.setdefault(i.key, []).append(i)
    an.rule_counts = Counter({r: 0 for r in RULES})
    an.rule_counts.update(i.rule for i in issues)
    return an


def analyze_path(path: str | Path, views: dict[str, View] | None = None) -> Analysis:
    return analyze_loaded(load(path), views)
