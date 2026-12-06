"""Small helpers: number format, CSV and JSON text, blank test."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

Table = tuple[list[str], list[list[str]]]


def num(n: int) -> str:
    return f"{n:,}"


def to_csv(table: Table) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(table[0])
    w.writerows(table[1])
    return buf.getvalue()


def dump_json(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def is_blank(v: Any) -> bool:
    """None, empty or whitespace string, empty list or empty object. 0 and False are values."""
    if v is None:
        return True
    if isinstance(v, str):
        return not v.strip()
    if isinstance(v, (list, dict)):
        return not v
    return False
