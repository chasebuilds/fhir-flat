"""Builders for small clean resources and a way to run the whole pipeline on them."""

import copy
import json
from typing import Any

from fhir_flat.analysis import Analysis, analyze_loaded
from fhir_flat.loader import load_inputs

DEL = object()
SYS = "http://example.org/codes/sample"


def make(base: dict[str, Any], **kw: Any) -> dict[str, Any]:
    d = copy.deepcopy(base)
    for k, v in kw.items():
        if v is DEL:
            d.pop(k, None)
        else:
            d[k] = v
    return d


def pat(rid="p1", **kw):
    return make({"resourceType": "Patient", "id": rid, "name": [{"family": "Testpatient"}],
                 "gender": "female", "birthDate": "1980-01-01"}, **kw)


def enc(rid="e1", pid="p1", **kw):
    return make({"resourceType": "Encounter", "id": rid, "status": "finished",
                 "class": {"code": "AMB"}, "subject": {"reference": f"Patient/{pid}"},
                 "period": {"start": "2026-01-01T09:00:00Z", "end": "2026-01-01T10:00:00Z"}},
                **kw)


def obs(rid="o1", pid="p1", **kw):
    return make({"resourceType": "Observation", "id": rid, "status": "final",
                 "code": {"coding": [{"system": SYS, "code": "x1"}]},
                 "subject": {"reference": f"Patient/{pid}"},
                 "effectiveDateTime": "2026-01-01T09:30:00Z",
                 "valueQuantity": {"value": 1, "unit": "mg"}}, **kw)


def cond(rid="c1", pid="p1", **kw):
    return make({"resourceType": "Condition", "id": rid,
                 "clinicalStatus": {"coding": [{"system": SYS, "code": "active"}]},
                 "code": {"coding": [{"system": SYS, "code": "k1"}]},
                 "subject": {"reference": f"Patient/{pid}"}}, **kw)


def med(rid="m1", pid="p1", **kw):
    return make({"resourceType": "MedicationRequest", "id": rid, "status": "active",
                 "intent": "order",
                 "medicationCodeableConcept": {"coding": [{"system": SYS, "code": "d1"}]},
                 "subject": {"reference": f"Patient/{pid}"}}, **kw)


def prac(rid="pr1", **kw):
    return make({"resourceType": "Practitioner", "id": rid, "name": [{"family": "Fakedoc"}]},
                **kw)


def org(rid="org1", **kw):
    return make({"resourceType": "Organization", "id": rid, "name": "Fictional Org"}, **kw)


def bundle(resources, kind="collection", urls=None):
    entries = []
    for i, r in enumerate(resources):
        e: dict[str, Any] = {"resource": r}
        if urls and urls[i]:
            e["fullUrl"] = urls[i]
        entries.append(e)
    return {"resourceType": "Bundle", "type": kind, "entry": entries}


def run_files(files: dict[str, Any], views=None) -> Analysis:
    inputs = []
    for name, v in files.items():
        if isinstance(v, bytes):
            data = v
        elif isinstance(v, str):
            data = v.encode("utf-8")
        elif name.endswith(".ndjson"):
            data = "".join((x if isinstance(x, str) else json.dumps(x)) + "\n"
                           for x in v).encode("utf-8")
        else:
            data = json.dumps(v).encode("utf-8")
        inputs.append((name, data))
    return analyze_loaded(load_inputs(inputs), views)


def run(resources, views=None) -> Analysis:
    return run_files({"t.json": bundle(resources)}, views)


def rules(resources, views=None) -> list[str]:
    return sorted(i.rule for i in run(resources, views).issues)
