"""FHIR-style date, dateTime and instant checks (format first, then calendar value)."""

from __future__ import annotations

import calendar
import re
from datetime import UTC, datetime, timedelta

_DATE = re.compile(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", re.ASCII)
_TIME = r"T(\d{2}):(\d{2}):(\d{2})(\.\d+)?(Z|[+-]\d{2}:\d{2})"
_DATETIME = re.compile(r"(\d{4})(?:-(\d{2})(?:-(\d{2})(?:" + _TIME + r")?)?)?", re.ASCII)
_INSTANT = re.compile(r"(\d{4})-(\d{2})-(\d{2})" + _TIME, re.ASCII)
_PATTERNS = {"date": _DATE, "dateTime": _DATETIME, "instant": _INSTANT}


def _parts(s: str, kind: str) -> tuple[re.Match[str], list[str | None]] | None:
    if not isinstance(s, str) or kind not in _PATTERNS:
        return None
    m = _PATTERNS[kind].fullmatch(s)
    if not m:
        return None
    g = list(m.groups())
    if kind == "date":
        g += [None] * 6
    return m, g


def check_temporal(s: object, kind: str) -> str | None:
    """None when fine, 'format' when the shape is wrong, 'value' when the date cannot exist."""
    if not isinstance(s, str):
        return "format"
    got = _parts(s, kind)
    if got is None:
        return "format"
    g = got[1]
    year = int(g[0] or 0)
    month = int(g[1]) if g[1] else 1
    day = int(g[2]) if g[2] else 1
    if year < 1 or not 1 <= month <= 12 or not 1 <= day <= calendar.monthrange(year, month)[1]:
        return "value"
    if g[3] is not None:
        if int(g[3]) > 23 or int(g[4] or 0) > 59 or int(g[5] or 0) > 59:
            return "value"
        tz = g[7]
        if tz and tz != "Z" and (int(tz[1:3]) > 23 or int(tz[4:6]) > 59):
            return "value"
    return None


def parse_temporal(s: object, kind: str) -> datetime | None:
    """A timezone-aware UTC datetime (partial dates take their first moment), or None."""
    if check_temporal(s, kind) is not None or not isinstance(s, str):
        return None
    g = _parts(s, kind)[1]  # type: ignore[index]
    dt = datetime(int(g[0] or 1), int(g[1] or 1), int(g[2] or 1), int(g[3] or 0),
                  int(g[4] or 0), int(g[5] or 0), tzinfo=UTC)
    tz = g[7]
    if tz and tz != "Z":
        off = timedelta(hours=int(tz[1:3]), minutes=int(tz[4:6]))
        dt = dt - off if tz[0] == "+" else dt + off
    return dt


def parse_any(s: object) -> datetime | None:
    """Parse as an instant, then dateTime, then date."""
    for kind in ("instant", "dateTime"):
        dt = parse_temporal(s, kind)
        if dt:
            return dt
    return None
