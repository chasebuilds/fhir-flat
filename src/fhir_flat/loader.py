"""Read JSON bundles, single resources, JSON arrays and NDJSON files from a path."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fhir_flat.model import Issue, Item


class InputError(ValueError):
    """The input path cannot be used."""


@dataclass
class Loaded:
    items: list[Item] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    bundles: int = 0


def read_inputs(path: str | Path) -> list[tuple[str, bytes]]:
    p = Path(path)
    if p.is_file():
        return [(p.name, p.read_bytes())]
    if p.is_dir():
        found = sorted((f for f in p.iterdir()
                        if f.is_file() and f.suffix.lower() in (".json", ".ndjson")),
                       key=lambda f: f.name)
        if not found:
            raise InputError(f"no .json or .ndjson files in {path}")
        return [(f.name, f.read_bytes()) for f in found]
    raise InputError(f"not a file or folder: {path}")


def _bad_json(name: str, where: str, e: json.JSONDecodeError) -> Issue:
    return Issue("FF001", name, where, "", "", "", f"not valid JSON at line {e.lineno} "
                 f"column {e.colno}")


class _Reader:
    def __init__(self) -> None:
        self.out = Loaded()
        self.order = 0

    def add(self, resource: Any, name: str, where: str, bundle: int | None = None,
            url: str = "") -> None:
        self.order += 1
        self.out.items.append(Item(resource, name, where, bundle, url, self.order))

    def value(self, v: Any, name: str, where: str) -> None:
        if isinstance(v, dict) and v.get("resourceType") == "Bundle":
            self.out.bundles += 1
            bno = self.out.bundles
            entries = v.get("entry")
            for i, e in enumerate(entries if isinstance(entries, list) else []):
                if not isinstance(e, dict) or "resource" not in e:
                    continue
                url = e.get("fullUrl")
                self.add(e["resource"], name, f"{where} entry[{i}]".strip(), bno,
                         url if isinstance(url, str) else "")
        else:
            self.add(v, name, where)


def load_inputs(inputs: list[tuple[str, bytes]]) -> Loaded:
    rd = _Reader()
    for name, data in inputs:
        rd.out.files.append(name)
        text = data.decode("utf-8-sig", errors="replace")
        if name.lower().endswith(".ndjson"):
            for n, line in enumerate(text.split("\n"), 1):
                if not line.strip():
                    continue
                try:
                    v = json.loads(line)
                except json.JSONDecodeError as e:
                    rd.out.issues.append(_bad_json(name, f"line {n}", e))
                    continue
                rd.value(v, name, f"line {n}")
            continue
        try:
            v = json.loads(text)
        except json.JSONDecodeError as e:
            rd.out.issues.append(_bad_json(name, "", e))
            continue
        if isinstance(v, list):
            for i, x in enumerate(v):
                rd.value(x, name, f"[{i}]")
        else:
            rd.value(v, name, "")
    return rd.out


def load(path: str | Path) -> Loaded:
    return load_inputs(read_inputs(path))
