"""Seeded synthetic data. Every rule is planted a known number of times.

All names, ids and systems are invented. Codes are plain sample codes, not a terminology
reference. The generator never reads the clock: every date comes from the seeded Random.
"""

from __future__ import annotations

import copy
import json
import random
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fhir_flat.views import VIEWS_TOML

DEFAULT_SEED = 20261
PLANTED = {"FF001": 2, "FF002": 2, "FF003": 3, "FF004": 2, "FF005": 4, "FF006": 5,
           "FF007": 4, "FF008": 3, "FF009": 4, "FF010": 3, "FF011": 5, "FF012": 2,
           "FF013": 3, "FF014": 2, "FF015": 2, "FF016": 2}

BASE = "http://example.org"
GIVEN = ["Alpha", "Bravo", "Delta", "Echo", "Foxtrot", "Gamma", "Kilo", "Lima", "Mike", "Nova",
         "Oscar", "Papa"]
FAMILY = ["Testpatient", "Sampleperson", "Fakefamily", "Demosubject"]
CITIES = ["Testville", "Sampleton", "Demoburg"]
LABS = [  # code, display, unit, low, high
    ("2951-2", "Sodium", "mmol/L", 135, 145), ("2823-3", "Potassium", "mmol/L", 3.5, 5.1),
    ("2160-0", "Creatinine", "mg/dL", 0.6, 1.3), ("2345-7", "Glucose", "mg/dL", 70, 110),
    ("718-7", "Hemoglobin", "g/dL", 12, 16)]
VITALS = [("8867-4", "Heart rate", "beats/min", 60, 100),
          ("8480-6", "Systolic BP", "mmHg", 90, 130),
          ("8310-5", "Body temperature", "Cel", 36.1, 37.8)]
CONDITIONS = [("c-htn", "Hypertension"), ("c-t2d", "Type 2 diabetes"), ("c-asth", "Asthma"),
              ("c-ckd", "Chronic kidney disease"), ("c-copd", "COPD")]
DRUGS = [("rx-lisin", "Lisinopril 10 mg tablet"), ("rx-metf", "Metformin 500 mg tablet"),
         ("rx-albu", "Albuterol inhaler"), ("rx-amlo", "Amlodipine 5 mg tablet")]


@dataclass
class Demo:
    files: dict[str, bytes]
    planted: dict[str, int]


def z(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def ref(rtype: str, rid: str) -> dict[str, str]:
    return {"reference": f"{rtype}/{rid}"}


def coding(system: str, code: str, display: str | None = None) -> dict[str, Any]:
    c: dict[str, Any] = {"system": f"{BASE}/codes/{system}", "code": code}
    if display:
        c["display"] = display
    return c


def build(seed: int = DEFAULT_SEED) -> Demo:
    rng = random.Random(seed)

    def pick(seq: list[Any]) -> Any:
        return seq[rng.randrange(len(seq))]

    orgs = [{"resourceType": "Organization", "id": f"org{i}",
             "identifier": [{"system": f"{BASE}/fhir/org-id", "value": f"ORG-{i:04d}"}],
             "name": name, "active": True,
             "type": [{"coding": [coding("org-type", kind)]}],
             "address": [{"line": ["1 Nowhere Lane"], "city": city, "state": "ZZ"}]}
            for i, (name, kind, city) in enumerate(
                [("Fictional Valley Hospital", "hosp", "Testville"),
                 ("Imaginary Lakes Clinic", "clinic", "Sampleton"),
                 ("Sample Ridge Health", "clinic", "Demoburg")], 1)]
    orgs[1]["partOf"] = ref("Organization", "org1")
    prs = [{"resourceType": "Practitioner", "id": f"pr{i}",
            "identifier": [{"system": f"{BASE}/fhir/practitioner-id", "value": f"PR-{100 + i}"}],
            "active": True,
            "name": [{"family": pick(["Fakedoc", "Samplemd"]), "given": [pick(GIVEN)]}],
            "qualification": [{"code": {"coding": [
                coding("qualification", pick(["MD", "NP", "RN"]))]}}]}
           for i in range(1, 7)]

    def make_patient(n: int) -> dict[str, Any]:
        p: dict[str, Any] = {
            "resourceType": "Patient", "id": f"p{n:03d}",
            "identifier": [{"system": f"{BASE}/fhir/mrn", "value": f"TM{100000 + n * 17}"}],
            "active": True, "name": [{"family": pick(FAMILY), "given": [pick(GIVEN)]}],
            "gender": pick(["male", "female", "other"]),
            "birthDate": f"{rng.randrange(1940, 2006)}-{rng.randrange(1, 13):02d}-"
                         f"{rng.randrange(1, 29):02d}",
            "address": [{"line": ["1 Nowhere Lane"], "city": pick(CITIES), "state": "ZZ"}],
            "managingOrganization": ref("Organization", f"org{rng.randrange(1, 4)}"),
            "generalPractitioner": [ref("Practitioner", f"pr{rng.randrange(1, 7)}")]}
        if rng.random() < 0.5:
            p["extension"] = [{"url": f"{BASE}/fhir/ext/ethnicity",
                               "valueString": pick(["sample-group-a", "sample-group-b"])}]
        return p

    patients = [make_patient(n) for n in range(1, 37)]
    encs: list[dict[str, Any]] = []
    obs: list[dict[str, Any]] = []
    conds: list[dict[str, Any]] = []
    meds: list[dict[str, Any]] = []
    t0 = datetime(2026, 1, 5)

    def make_enc(pid: str, start: datetime, hours: int, num: int) -> dict[str, Any]:
        return {"resourceType": "Encounter", "id": f"e{num:04d}",
                "identifier": [{"system": f"{BASE}/fhir/encounter-no", "value": f"ENC-{num}"}],
                "status": "finished",
                "class": {"system": f"{BASE}/codes/encounter-class",
                          "code": pick(["AMB", "AMB", "IMP", "EMER"])},
                "type": [{"coding": [coding("encounter-type",
                                            pick(["visit", "followup", "admit"]))]}],
                "subject": ref("Patient", pid),
                "participant": [{"individual": ref("Practitioner", f"pr{rng.randrange(1, 7)}")}],
                "serviceProvider": ref("Organization", f"org{rng.randrange(1, 4)}"),
                "period": {"start": z(start), "end": z(start + timedelta(hours=hours))},
                "reasonCode": [{"coding": [coding("reason",
                                                  pick(["r-cough", "r-pain", "r-check"]))]}]}

    n_enc = n_obs = 0
    for p in patients:
        for _ in range(pick([1, 2, 2, 3])):
            n_enc += 1
            start = t0 + timedelta(days=rng.randrange(0, 250), hours=rng.randrange(7, 18),
                                   minutes=15 * rng.randrange(4))
            e = make_enc(p["id"], start, rng.randrange(1, 72), n_enc)
            encs.append(e)
            for _ in range(rng.randrange(2, 5)):
                n_obs += 1
                eff = start + timedelta(minutes=10)
                o: dict[str, Any] = {
                    "resourceType": "Observation", "id": f"o{n_obs:04d}", "status": "final",
                    "subject": ref("Patient", p["id"]), "encounter": ref("Encounter", e["id"]),
                    "effectiveDateTime": z(eff), "issued": z(eff + timedelta(hours=1)),
                    "performer": [ref("Practitioner", f"pr{rng.randrange(1, 7)}")]}
                if rng.random() < 0.2:
                    o["category"] = [{"coding": [coding("obs-category", "survey")]}]
                    o["code"] = {"coding": [coding("sample-obs", "SCR-1", "Sample screening")]}
                    o["valueString"] = pick(["negative", "positive"])
                else:
                    lab = rng.random() < 0.65
                    code, disp, unit, lo, hi = pick(LABS if lab else VITALS)
                    v = round(rng.uniform(lo * 0.8, hi * 1.2), 1)
                    o["category"] = [{"coding": [coding(
                        "obs-category", "laboratory" if lab else "vital-signs")]}]
                    o["code"] = {"coding": [coding("sample-obs", code, disp)]}
                    o["valueQuantity"] = {"value": v, "unit": unit}
                    o["referenceRange"] = [{"low": {"value": lo}, "high": {"value": hi}}]
                    flag = "L" if v < lo else "H" if v > hi else "N"
                    o["interpretation"] = [{"coding": [coding("interpretation", flag)]}]
                obs.append(o)
        if rng.random() < 0.75:
            code, disp = pick(CONDITIONS)
            conds.append({
                "resourceType": "Condition", "id": f"c{len(conds) + 1:04d}",
                "clinicalStatus": {"coding": [coding("condition-clinical",
                                                     pick(["active", "active", "resolved"]))]},
                "verificationStatus": {"coding": [coding("condition-verification", "confirmed")]},
                "category": [{"coding": [coding("condition-category", "problem-list-item")]}],
                "code": {"coding": [coding("sample-condition", code, disp)]},
                "subject": ref("Patient", p["id"]),
                "onsetDateTime": f"{rng.randrange(2015, 2026)}-{rng.randrange(1, 13):02d}-"
                                 f"{rng.randrange(1, 29):02d}",
                "recordedDate": z(t0 + timedelta(days=rng.randrange(0, 200)))})
        if rng.random() < 0.7:
            code, disp = pick(DRUGS)
            meds.append({
                "resourceType": "MedicationRequest", "id": f"m{len(meds) + 1:04d}",
                "status": pick(["active", "active", "completed"]), "intent": "order",
                "medicationCodeableConcept": {"coding": [coding("sample-rx", code, disp)]},
                "subject": ref("Patient", p["id"]),
                "requester": ref("Practitioner", f"pr{rng.randrange(1, 7)}"),
                "authoredOn": z(t0 + timedelta(days=rng.randrange(0, 250))),
                "dosageInstruction": [{"text": pick(["1 tablet daily", "1 tablet twice daily",
                                                     "2 puffs as needed"])}]})

    # Deceased patients: one encounter before death, one after (FF014 x2).
    deceased = []
    gone = [("p101", datetime(2026, 2, 1)), ("p102", datetime(2026, 2, 10))]
    for k, (pid, died) in enumerate(gone):
        p = make_patient(int(pid[1:]))
        p["birthDate"] = f"19{40 + k * 5}-06-1{k + 1}"
        p["deceasedDateTime"] = z(died)
        deceased.append(p)
        for start in [datetime(2026, 1, 10 + k, 9), datetime(2026, 3, 5 + k, 9)]:
            n_enc += 1
            encs.append(make_enc(pid, start, 1, n_enc))

    # Pools of resources still clean; each plant takes its victims out of the pool.
    def take(pool: list[dict[str, Any]], n: int,
             pred: Callable[[dict[str, Any]], bool] = lambda r: True) -> list[dict[str, Any]]:
        got = rng.sample([r for r in pool if pred(r)], n)
        for g in got:
            pool.remove(g)
        return got

    half_a = {p["id"] for p in patients[:18]}
    pp, ep, op, cp, mp = list(patients), list(encs[:-4]), list(obs), list(conds), list(meds)

    a, b, c = take(pp, 3)
    del a["birthDate"]
    b["birthDate"] = "03/14/1985"
    c["birthDate"] = "1990-02-30"
    bad_birth = {a["id"], b["id"], c["id"]}
    take(pp, 1)[0]["gender"] = "M"
    for p in take(pp, 3):
        p["favouriteColor"] = "teal"
    dup_a = copy.deepcopy(take(pp, 1, lambda p: p["id"] in half_a)[0])
    dup_b = copy.deepcopy(take(pp, 1, lambda p: p["id"] not in half_a)[0])

    def born(o: dict[str, Any]) -> str:
        return o["subject"]["reference"].split("/")[1] if "subject" in o else ""

    del take(op, 1)[0]["status"]
    del take(op, 1)[0]["code"]
    del take(op, 1)[0]["subject"]
    take(op, 1)[0]["status"] = "done"
    take(op, 1)[0]["effectiveDateTime"] = "2026-03-04 10:00"
    take(op, 1)[0]["issued"] = "2026-02-01T10:00:00"
    take(op, 1)[0]["effectiveDateTime"] = "2026-04-31T09:00:00Z"
    for o in take(op, 2):
        del o["code"]["coding"][0]["system"]
    for o in take(op, 3, lambda o: "valueQuantity" in o):
        del o["valueQuantity"]["unit"]
    for o in take(op, 3, lambda o: born(o) not in bad_birth and "subject" in o):
        by = next(p for p in patients if p["id"] == born(o))
        bd = datetime.strptime(by["birthDate"], "%Y-%m-%d")
        o["effectiveDateTime"] = z(bd - timedelta(days=rng.randrange(30, 400)))
    for o in take(op, 2):
        o["deviceNote"] = "sample note"
    take(op, 1)[0]["encounter"] = ref("Encounter", "e9999")
    del take(op, 1)[0]["id"]
    dup_o = copy.deepcopy(take(op, 1)[0])
    moved_o = take(op, 1)[0]
    obs.remove(moved_o)

    del take(ep, 1)[0]["subject"]
    take(ep, 1)[0]["subject"] = ref("Patient", "p999")
    take(ep, 1)[0]["period"]["start"] = "2026-13-02T08:00:00Z"
    take(ep, 1)[0]["status"] = "completed"
    for e in take(ep, 2):
        s = datetime.strptime(e["period"]["start"], "%Y-%m-%dT%H:%M:%SZ")
        e["period"]["end"] = z(s - timedelta(hours=2))
    moved_e = take(ep, 1)[0]
    encs.remove(moved_e)

    take(cp, 1)[0]["onsetDateTime"] = "March 2024"
    del take(cp, 1)[0]["code"]["coding"][0]["system"]
    take(cp, 1)[0]["clinicalStatus"]["coding"][0]["code"] = "ongoing"
    del take(cp, 1)[0]["id"]

    for m in take(mp, 3):
        cid = f"pr-c{m['id'][1:]}"
        m["contained"] = [{"resourceType": "Practitioner", "id": cid,
                           "name": [{"family": "Fakedoc", "given": ["Contained"]}]}]
        m["requester"] = {"reference": f"#{cid}"}
    take(mp, 1)[0]["requester"] = ref("Practitioner", "pr99")
    del take(mp, 1)[0]["medicationCodeableConcept"]["coding"][0]["system"]
    take(mp, 1)[0]["intent"] = "request"

    def entry(r: dict[str, Any]) -> dict[str, Any]:
        rid = r.get("id", "x")
        return {"fullUrl": f"{BASE}/fhir/{r['resourceType']}/{rid}", "resource": r}

    bad_pat = {"resourceType": "Patiant", "id": "px01", "name": [{"family": "Testpatient"}]}
    bad_obs = {"resourceType": "Observatoin", "id": "ox01", "status": "final"}
    # patients: first half in the bundle, second half in Patient.ndjson, one duplicate each way
    clinic = [*orgs, *prs, *patients[:18], dup_b, *meds, bad_pat]
    clinic_b = {"resourceType": "Bundle", "id": "clinic-export", "type": "collection",
                "entry": [entry(r) for r in clinic]}
    patient_lines = [*patients[18:], *deceased, dup_a]

    # transaction bundle with urn:uuid references and no ids
    def urn() -> str:
        return f"urn:uuid:{uuid.UUID(int=rng.getrandbits(128), version=4)}"

    u_p1, u_p2, u_e1, u_o1, u_c1 = urn(), urn(), urn(), urn(), urn()
    tx = [
        (u_p1, {"resourceType": "Patient", "name": [{"family": "Demosubject", "given": ["Zulu"]}],
                "gender": "female", "birthDate": "1988-04-02"}),
        (u_p2, {"resourceType": "Patient", "name": [{"family": "Fakefamily", "given": ["Yankee"]}],
                "gender": "male", "birthDate": "1971-11-23"}),
        (u_e1, {"resourceType": "Encounter", "status": "finished",
                "class": {"system": f"{BASE}/codes/encounter-class", "code": "AMB"},
                "subject": {"reference": u_p1},
                "period": {"start": "2026-06-01T09:00:00Z", "end": "2026-06-01T09:40:00Z"}}),
        (u_o1, {"resourceType": "Observation", "status": "final",
                "code": {"coding": [coding("sample-obs", "2951-2", "Sodium")]},
                "subject": {"reference": u_p1}, "encounter": {"reference": u_e1},
                "effectiveDateTime": "2026-06-01T09:10:00Z",
                "valueQuantity": {"value": 139, "unit": "mmol/L"}}),
        (u_c1, {"resourceType": "Condition",
                "code": {"coding": [coding("sample-condition", "c-htn", "Hypertension")]},
                "subject": {"reference": u_p2}, "encounter": {"reference": urn()}}),
    ]
    tx_b = {"resourceType": "Bundle", "type": "transaction", "entry": [
        {"fullUrl": u, "resource": r, "request": {"method": "POST", "url": r["resourceType"]}}
        for u, r in tx]}

    def j(v: Any) -> str:
        return json.dumps(v, indent=2, ensure_ascii=False) + "\n"

    def nd(rows: list[Any]) -> str:
        return "".join(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n"
                       for r in rows)

    cond_lines = [json.dumps(r, separators=(",", ":")) for r in conds]
    cond_lines.insert(4, '{"resourceType":"Condition","id":"c9999","code":{"coding":[')
    small = j({"resourceType": "Bundle", "type": "collection",
               "entry": [entry(r) for r in prs]})
    cut = small[:int(len(small) * 0.6)]
    cut = cut[:cut.rfind("\n") + 1]
    text = {
        "clinic.json": j(clinic_b),
        "transaction.json": j(tx_b),
        "truncated.json": cut,
        "Patient.ndjson": nd(patient_lines),
        "Encounter.ndjson": nd([*encs, moved_o]),
        "Observation.ndjson": nd([*obs, moved_e, dup_o, bad_obs]),
        "Condition.ndjson": "\n".join(cond_lines) + "\n",
        "views.toml": VIEWS_TOML,
    }
    return Demo({k: v.encode("utf-8") for k, v in text.items()}, dict(PLANTED))


def write_demo(folder: str | Path, seed: int = DEFAULT_SEED) -> list[Path]:
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, data in build(seed).files.items():
        p = out / name
        p.write_bytes(data)
        paths.append(p)
    return paths
