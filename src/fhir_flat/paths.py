"""A small FHIRPath-like path engine.

Supported steps, joined with dots:
  name            a child element (arrays are flattened)
  name[2]         the third value of that step's results
  name[x]         a choice element such as value[x] (valueQuantity, valueString, ...)
  first() last()  first or last result
  count()         number of results     exists()  empty()  true or false
  where(p = 'v')  keep objects whose child path p equals v (also !=, numbers, true, false)
  extension('u')  extension objects with url u
Every result carries a pointer (the keys and indexes that led to it) so a finding can say where.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from fhir_flat.util import is_blank

Node = tuple[Any, tuple[Any, ...]]

NAME = r"[A-Za-z_][A-Za-z0-9_]*"
FIELD = re.compile(rf"^({NAME})(\[x\])?(?:\[([0-9]+)\])?$")
FUNC = re.compile(r"^(first|last|count|exists|empty)\(\)$")
EXT = re.compile(r"^extension\(\s*'((?:[^']|'')*)'\s*\)$")
WHERE = re.compile(rf"^where\(\s*({NAME}(?:\.{NAME})*)\s*(!=|=)\s*"
                   r"('(?:[^']|'')*'|-?[0-9]+(?:\.[0-9]+)?|true|false)\s*\)$")


class PathError(ValueError):
    """The path text is not valid."""


@dataclass(frozen=True)
class Step:
    kind: str  # field, func, where, ext
    name: str = ""
    poly: bool = False
    index: int | None = None
    op: str = "="
    arg: Any = None


def split_steps(expr: str) -> list[str]:
    parts: list[str] = []
    cur: list[str] = []
    depth = 0
    quoted = False
    for ch in expr:
        if ch == "'":
            quoted = not quoted
        elif not quoted and ch == "(":
            depth += 1
        elif not quoted and ch == ")":
            depth -= 1
        if ch == "." and not quoted and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if quoted or depth != 0:
        raise PathError(f"unbalanced quote or bracket in {expr!r}")
    parts.append("".join(cur))
    return parts


def _literal(raw: str) -> Any:
    if raw.startswith("'"):
        return raw[1:-1].replace("''", "'")
    if raw in ("true", "false"):
        return raw == "true"
    return float(raw) if "." in raw else int(raw)


def _parse_step(text: str, expr: str) -> Step:
    text = text.strip()
    if not text:
        raise PathError(f"empty step in {expr!r}")
    if m := FIELD.match(text):
        return Step("field", m.group(1), bool(m.group(2)), int(m.group(3)) if m.group(3) else None)
    if m := FUNC.match(text):
        return Step("func", m.group(1))
    if m := EXT.match(text):
        return Step("ext", arg=m.group(1).replace("''", "'"))
    if m := WHERE.match(text):
        return Step("where", m.group(1), op=m.group(2), arg=_literal(m.group(3)))
    raise PathError(f"cannot read step {text!r} in {expr!r}")


@lru_cache(maxsize=1024)
def compile_path(expr: str) -> tuple[Step, ...]:
    if not isinstance(expr, str) or not expr.strip():
        raise PathError("path is empty")
    return tuple(_parse_step(p, expr) for p in split_steps(expr))


def _children(value: Any, step: Step) -> list[tuple[str, Any]]:
    if not isinstance(value, dict):
        return []
    if step.poly:
        n = len(step.name)
        return [(k, value[k]) for k in sorted(value)
                if k.startswith(step.name) and len(k) > n and k[n].isupper()]
    return [(step.name, value[step.name])] if step.name in value else []


def _equal(v: Any, lit: Any) -> bool:
    if isinstance(lit, bool):
        return isinstance(v, bool) and v == lit
    if isinstance(lit, (int, float)):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and float(v) == float(lit)
    return isinstance(v, str) and v == lit


def _apply(step: Step, nodes: list[Node]) -> list[Node]:
    if step.kind == "field":
        out: list[Node] = []
        for value, ptr in nodes:
            for key, child in _children(value, step):
                if isinstance(child, list):
                    out.extend((c, ptr + (key, i)) for i, c in enumerate(child) if c is not None)
                elif child is not None:
                    out.append((child, ptr + (key,)))
        if step.index is not None:
            return out[step.index:step.index + 1]
        return out
    if step.kind == "func":
        if step.name == "first":
            return nodes[:1]
        if step.name == "last":
            return nodes[-1:]
        if step.name == "count":
            return [(len(nodes), ())]
        if step.name == "exists":
            return [(bool(nodes), ())]
        return [(not nodes, ())]
    if step.kind == "ext":
        out = []
        for value, ptr in nodes:
            exts = value.get("extension") if isinstance(value, dict) else None
            if isinstance(exts, list):
                out.extend((e, ptr + ("extension", i)) for i, e in enumerate(exts)
                           if isinstance(e, dict) and e.get("url") == step.arg)
        return out
    out = []
    sub = tuple(compile_path(step.name))
    for node in nodes:
        found = [v for v, _ in _run(sub, [node])]
        hit = any(_equal(v, step.arg) for v in found)
        if step.op == "=" and hit or step.op == "!=" and found and not hit:
            out.append(node)
    return out


def _run(steps: tuple[Step, ...], nodes: list[Node]) -> list[Node]:
    for s in steps:
        nodes = _apply(s, nodes)
    return nodes


def evaluate(expr: str, resource: Any) -> list[Node]:
    """Every (value, pointer) the path reaches in the resource."""
    return _run(compile_path(expr), [(resource, ())])


def values(expr: str, resource: Any) -> list[Any]:
    return [v for v, _ in evaluate(expr, resource)]


def text(value: Any) -> str:
    """A cell: strings as they are, booleans as true/false, objects as compact JSON."""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def first_names(expr: str) -> tuple[str, bool]:
    """The top-level element a path starts from, and whether it is a choice element."""
    s = compile_path(expr)[0]
    if s.kind == "field":
        return s.name, s.poly
    if s.kind == "ext":
        return "extension", False
    raise PathError(f"a path must start with an element name: {expr!r}")


def locate(resource: Any, expr: str) -> tuple[tuple[Any, ...], bool]:
    """Pointer to where a path ends in the resource, and whether the end is missing.

    Follows plain element steps through the first value of each list. When an element is
    absent the pointer names where it would sit (parent plus the missing name).
    """
    steps = compile_path(expr)
    cur: Any = resource
    ptr: tuple[Any, ...] = ()
    for s in steps:
        if s.kind != "field":
            return (expr,), True
        kids = _children(cur, s)
        if not kids or is_blank(kids[0][1]):
            return ptr + (s.name + ("[x]" if s.poly else ""),), not kids
        key, val = kids[0]
        ptr += (key,)
        if isinstance(val, list):
            val = val[s.index or 0] if len(val) > (s.index or 0) else val[0]
            ptr += (s.index or 0,)
        cur = val
    return ptr, False
