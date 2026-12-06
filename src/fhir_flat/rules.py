"""The rule catalogue, FF001 and up."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str
    title: str


_RULES = [
    Rule("FF001", "error", "JSON could not be parsed"),
    Rule("FF002", "error", "Resource has no id"),
    Rule("FF003", "error", "Duplicate id within resource type"),
    Rule("FF004", "error", "Unknown resourceType"),
    Rule("FF005", "error", "Reference does not resolve"),
    Rule("FF006", "error", "Required element missing"),
    Rule("FF007", "error", "Date or time format wrong"),
    Rule("FF008", "error", "Date or time value invalid"),
    Rule("FF009", "warning", "Coding without system"),
    Rule("FF010", "warning", "Quantity value without unit"),
    Rule("FF011", "error", "Code not in the allowed list"),
    Rule("FF012", "error", "Encounter ends before it starts"),
    Rule("FF013", "error", "Observation dated before the patient was born"),
    Rule("FF014", "warning", "Encounter starts after the patient's death"),
    Rule("FF015", "warning", "Element not mapped by the view (schema drift)"),
    Rule("FF016", "warning", "NDJSON line type does not match the file name"),
]
RULES: dict[str, Rule] = {r.id: r for r in _RULES}
