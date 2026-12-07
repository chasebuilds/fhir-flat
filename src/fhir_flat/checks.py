"""The quality checks, FF001 and up. Detection order is stable: items in read order."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import PurePath
from typing import Any

from fhir_flat.model import KNOWN_TYPES, SUPPORTED, Issue, Item, Ptr, display_path
from fhir_flat.paths import evaluate, locate
from fhir_flat.refs import Resolver, iter_refs
from fhir_flat.temporal import Span, check_temporal, span, surely_before
from fhir_flat.util import is_blank
from fhir_flat.views import View


@dataclass(frozen=True)
class Drift:
    view: str
    rtype: str
    path: str
    count: int
    file: str
    where: str
    ptr: Ptr
    keys: tuple[tuple[str, str], ...] = ()


def _scan(node: Any, ptr: Ptr, codings: list[Ptr], quants: list[Ptr]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            p = ptr + (k,)
            if k == "coding" and isinstance(v, list):
                codings.extend(p + (i,) for i, c in enumerate(v)
                               if isinstance(c, dict) and is_blank(c.get("system")))
            elif (k == "valueQuantity" and isinstance(v, dict) and is_blank(v.get("unit"))
                  and not is_blank(v.get("value"))):
                quants.append(p)
            _scan(v, p, codings, quants)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _scan(v, ptr + (i,), codings, quants)


def check_items(items: list[Item], views: dict[str, View], resolver: Resolver
                ) -> tuple[list[Issue], list[Drift]]:
    issues: list[Issue] = []
    by_type: dict[str, list[View]] = {}
    for v in views.values():
        by_type.setdefault(v.resource, []).append(v)
    seen: dict[tuple[str, str], Item] = {}
    drift: dict[tuple[str, str], list[Any]] = {}

    def add(rule: str, it: Item, ptr: Ptr, text: str, missing: bool = False) -> None:
        issues.append(Issue(rule, it.file, it.where, it.rtype, it.eid,
                            display_path(it.rtype, ptr), text, ptr, missing))

    for it in items:
        res = it.resource
        rt = it.rtype
        if not isinstance(res, dict):
            issues.append(Issue("FF004", it.file, it.where, "", "", "", "resource is not a "
                                "JSON object"))
            continue
        if rt not in KNOWN_TYPES:
            shown = repr(res.get("resourceType")) if "resourceType" in res else "missing"
            add("FF004", it, ("resourceType",), f"resourceType {shown} is not a FHIR R4 "
                "resource type")
            continue
        if it.file.lower().endswith(".ndjson"):
            want = PurePath(it.file).name.split(".")[0]
            if want in KNOWN_TYPES and rt != want:
                add("FF016", it, ("resourceType",), f"{it.file} should hold {want} lines "
                    f"but this one is {rt}")
        if rt not in SUPPORTED:
            continue
        eid = it.eid
        if not eid:
            add("FF002", it, ("id",), f"{rt} has no id", True)
        else:
            first = seen.setdefault((rt, eid), it)
            if first is not it:
                at = f"{first.file} {first.where}".strip()
                add("FF003", it, ("id",), f"{rt} id '{eid}' is already used at {at}")
        codings: list[Ptr] = []
        quants: list[Ptr] = []
        _scan(res, (), codings, quants)
        for ref, ptr in iter_refs(res):
            if resolver.resolve(ref, it) is None:
                add("FF005", it, ptr, f"reference '{ref}' does not resolve")
        for ptr in codings:
            add("FF009", it, ptr + ("system",), "coding has no system", True)
        for ptr in quants:
            add("FF010", it, ptr + ("unit",), "valueQuantity has a value but no unit", True)
        for view in by_type.get(rt, ()):
            for req in view.required:
                nodes = evaluate(req, res)
                if all(is_blank(v) for v, _ in nodes):
                    ptr, missing = locate(res, req)
                    add("FF006", it, ptr, f"{rt}.{req} is {'missing' if missing else 'empty'}",
                        missing)
            for path, kind in view.dates.items():
                for v, ptr in evaluate(path, res):
                    bad = check_temporal(v, kind)
                    if bad == "format":
                        add("FF007", it, ptr, f"{v!r} is not a valid FHIR {kind}")
                    elif bad == "value":
                        add("FF008", it, ptr, f"{v!r} is the right shape but not a real {kind}")
            for path, allowed in view.codes.items():
                for v, ptr in evaluate(path, res):
                    if isinstance(v, str) and v not in allowed:
                        add("FF011", it, ptr, f"'{v}' is not one of {', '.join(allowed)}")
            for k in res:
                if not view.knows(k):
                    d = drift.setdefault((view.name, k), [0, it, (k,), rt, []])
                    d[0] += 1
                    d[4].append(it.key)
        _relational(it, rt, resolver, add)
    out: list[Drift] = []
    order = {n: i for i, n in enumerate(views)}
    for (vname, key), (n, it, ptr, rt, keys) in sorted(drift.items(),
                                                key=lambda kv: (order[kv[0][0]], kv[0][1])):
        out.append(Drift(vname, rt, f"{rt}.{key}", n, it.file, it.where, ptr, tuple(keys)))
        issues.append(Issue("FF015", it.file, it.where, rt, it.eid, f"{rt}.{key}",
                            f"{rt}.{key} appears in {n} resource{'s' if n != 1 else ''} but view "
                            f"'{vname}' does not map it", ptr))
    return issues, out


def _first_time(res: Any, expr: str, kind: str = "dateTime") -> tuple[Span, Ptr] | None:
    for v, ptr in evaluate(expr, res):
        got = span(v, kind)
        if got:
            return got, ptr
    return None


def _subject_patient(it: Item, resolver: Resolver) -> Item | None:
    for v, _ in evaluate("subject.reference", it.resource):
        if isinstance(v, str):
            t = resolver.target(v, it)
            if t and t.rtype == "Patient":
                return t
    return None


def _relational(it: Item, rt: str, resolver: Resolver, add: Any) -> None:
    # Partial dates cover a range ('2026-01' is all of January), so a pair is flagged only
    # when the order holds for every moment both values can mean.
    res = it.resource
    if rt == "Encounter":
        start = _first_time(res, "period.start")
        end = _first_time(res, "period.end")
        if start and end and surely_before(end[0], start[0]):
            add("FF012", it, end[1], f"period ends {res['period']['end']} before it starts "
                f"{res['period']['start']}")
        pat = _subject_patient(it, resolver)
        if start and pat:
            died = _first_time(pat.resource, "deceasedDateTime")
            if died and surely_before(died[0], start[0]):
                add("FF014", it, start[1], f"encounter starts after Patient/{pat.eid} died "
                    f"({pat.resource['deceasedDateTime']})")
    elif rt == "Observation":
        eff = (_first_time(res, "effectiveDateTime") or _first_time(res, "effectivePeriod.start")
               or _first_time(res, "effectiveInstant", "instant"))
        pat = _subject_patient(it, resolver)
        if eff and pat:
            for v, _ in evaluate("birthDate", pat.resource):
                born = span(v, "date")
                if born and surely_before(eff[0], born):
                    add("FF013", it, eff[1], f"effective {eff[0].lo.date()} is before Patient/"
                        f"{pat.eid} was born ({v})")


def rule_counts(issues: list[Issue]) -> Counter[str]:
    return Counter(i.rule for i in issues)
