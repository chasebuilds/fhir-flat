"""Reference resolution: Type/id, absolute URLs, contained (#id) and urn:uuid in bundles."""

from __future__ import annotations

from typing import Any

from fhir_flat.model import Item, Ptr


def parse_literal(ref: str) -> tuple[str, str] | None:
    """Type and id from 'Patient/p1', 'Patient/p1/_history/2' or an absolute URL."""
    path = ref.split("#", 1)[0].split("?", 1)[0]
    segs = [s for s in path.split("/") if s]
    if "_history" in segs:
        segs = segs[:segs.index("_history")]
    if len(segs) < 2:
        return None
    return segs[-2], segs[-1]


def iter_refs(node: Any, ptr: Ptr = ()):
    """Yield (reference text, pointer to it) for every Reference.reference string."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "reference" and isinstance(v, str):
                yield v, ptr + (k,)
            else:
                yield from iter_refs(v, ptr + (k,))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from iter_refs(v, ptr + (i,))


class Resolver:
    def __init__(self, items: list[Item]) -> None:
        self.index: dict[tuple[str, str], Item] = {}
        self.urn: dict[tuple[int | None, str], Item] = {}
        for it in items:
            if it.rtype and it.eid:
                self.index.setdefault((it.rtype, it.eid), it)
            if it.full_url:
                self.urn.setdefault((it.bundle, it.full_url), it)

    def resolve(self, ref: str, item: Item) -> tuple[str, str] | None:
        """(resource type, id) the reference points at, or None when it does not resolve."""
        ref = ref.strip()
        if not ref:
            return None
        if ref.startswith("#"):
            cid = ref[1:]
            if not cid:
                return (item.rtype, item.eid) if item.eid else None
            contained = item.resource.get("contained") if isinstance(item.resource, dict) else None
            for c in contained if isinstance(contained, list) else []:
                if isinstance(c, dict) and c.get("id") == cid \
                        and isinstance(c.get("resourceType"), str):
                    return c["resourceType"], cid
            return None
        if ref.startswith("urn:"):
            hit = self.urn.get((item.bundle, ref))
            return (hit.rtype, hit.eid) if hit and hit.eid else None
        lit = parse_literal(ref)
        if lit is not None and lit in self.index:
            return lit
        return None

    def target(self, ref: str, item: Item) -> Item | None:
        got = self.resolve(ref, item)
        if got is None:
            return None
        if ref.strip().startswith("urn:"):
            return self.urn.get((item.bundle, ref.strip()))
        return self.index.get(got)
