"""View definitions: which paths become which columns, and the per-view checks."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from fhir_flat.model import SUPPORTED
from fhir_flat.paths import PathError, compile_path, first_names

DEFAULT_IGNORE = ("id", "resourceType", "meta", "text", "contained", "extension",
                  "modifierExtension", "implicitRules", "language")
DATE_KINDS = ("date", "dateTime", "instant")
IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
VIEW_KEYS = {"resource", "required", "ignore", "columns", "dates", "codes"}

VIEWS_TOML = """# fhir-flat views. Edit and pass with --views.
# Each view turns one resource type into one table. Columns are simple paths:
#   a.b.c   a[1]   first()   where(system='...')   extension('url')   value[x]   count()
# A column may be { path = "...", ref = "Patient" } to resolve a reference to that type's id.
# required: paths that must be present (FF006). dates: path = date | dateTime | instant
# (FF007, FF008). codes: path = allowed codes (FF011). ignore: extra top-level elements the
# view accepts without calling them schema drift (FF015).

[view.patients]
resource = "Patient"
required = ["name", "birthDate"]

[view.patients.columns]
id = "id"
mrn = "identifier.where(system='http://example.org/fhir/mrn').first().value"
family = "name.first().family"
given = "name.first().given.first()"
gender = "gender"
birth_date = "birthDate"
deceased = "deceased[x]"
active = "active"
city = "address.first().city"
state = "address.first().state"
managing_org = { path = "managingOrganization", ref = "Organization" }
primary_practitioner = { path = "generalPractitioner", ref = "Practitioner" }
ethnicity = "extension('http://example.org/fhir/ext/ethnicity').valueString"

[view.patients.dates]
birthDate = "date"
deceasedDateTime = "dateTime"

[view.patients.codes]
gender = ["male", "female", "other", "unknown"]

[view.encounters]
resource = "Encounter"
required = ["status", "class", "subject"]

[view.encounters.columns]
id = "id"
status = "status"
class_code = "class.code"
type_code = "type.first().coding.first().code"
patient_id = { path = "subject", ref = "Patient" }
practitioner_id = { path = "participant.individual", ref = "Practitioner" }
provider_id = { path = "serviceProvider", ref = "Organization" }
start = "period.start"
end = "period.end"
reason_code = "reasonCode.first().coding.first().code"
identifier = "identifier.first().value"

[view.encounters.dates]
"period.start" = "dateTime"
"period.end" = "dateTime"

[view.encounters.codes]
status = [
    "planned", "arrived", "triaged", "in-progress", "onleave", "finished", "cancelled",
    "entered-in-error", "unknown",
]

[view.observations]
resource = "Observation"
required = ["status", "code", "subject"]

[view.observations.columns]
id = "id"
status = "status"
category = "category.first().coding.first().code"
code = "code.coding.first().code"
code_system = "code.coding.first().system"
display = "code.coding.first().display"
patient_id = { path = "subject", ref = "Patient" }
encounter_id = { path = "encounter", ref = "Encounter" }
effective = "effective[x]"
issued = "issued"
value_number = "valueQuantity.value"
value_comparator = "valueQuantity.comparator"
value_unit = "valueQuantity.unit"
value_string = "valueString"
value_code = "valueCodeableConcept.coding.first().code"
interpretation = "interpretation.first().coding.first().code"
ref_low = "referenceRange.first().low.value"
ref_high = "referenceRange.first().high.value"
performer_id = { path = "performer", ref = "Practitioner" }

[view.observations.dates]
effectiveDateTime = "dateTime"
issued = "instant"

[view.observations.codes]
status = [
    "registered", "preliminary", "final", "amended", "corrected", "cancelled",
    "entered-in-error", "unknown",
]

[view.conditions]
resource = "Condition"
required = ["code", "subject"]

[view.conditions.columns]
id = "id"
clinical_status = "clinicalStatus.coding.first().code"
verification_status = "verificationStatus.coding.first().code"
category = "category.first().coding.first().code"
code = "code.coding.first().code"
code_system = "code.coding.first().system"
display = "code.coding.first().display"
patient_id = { path = "subject", ref = "Patient" }
encounter_id = { path = "encounter", ref = "Encounter" }
onset = "onsetDateTime"
recorded = "recordedDate"

[view.conditions.dates]
onsetDateTime = "dateTime"
recordedDate = "dateTime"

[view.conditions.codes]
"clinicalStatus.coding.code" = [
    "active", "recurrence", "relapse", "inactive", "remission", "resolved",
]
"verificationStatus.coding.code" = [
    "unconfirmed", "provisional", "differential", "confirmed", "refuted", "entered-in-error",
]

[view.medication_requests]
resource = "MedicationRequest"
required = ["status", "intent", "medication[x]", "subject"]

[view.medication_requests.columns]
id = "id"
status = "status"
intent = "intent"
medication_code = "medication[x].coding.first().code"
medication_system = "medication[x].coding.first().system"
medication = "medication[x].coding.first().display"
patient_id = { path = "subject", ref = "Patient" }
encounter_id = { path = "encounter", ref = "Encounter" }
requester_id = { path = "requester", ref = "Practitioner" }
authored = "authoredOn"
dose_text = "dosageInstruction.first().text"

[view.medication_requests.dates]
authoredOn = "dateTime"

[view.medication_requests.codes]
status = [
    "active", "on-hold", "cancelled", "completed", "entered-in-error", "stopped", "draft",
    "unknown",
]
intent = [
    "proposal", "plan", "order", "original-order", "reflex-order", "filler-order",
    "instance-order", "option",
]

[view.practitioners]
resource = "Practitioner"
required = ["name"]

[view.practitioners.columns]
id = "id"
family = "name.first().family"
given = "name.first().given.first()"
active = "active"
qualification = "qualification.first().code.coding.first().code"
practitioner_no = "identifier.where(system='http://example.org/fhir/practitioner-id').first().value"

[view.organizations]
resource = "Organization"
required = ["name"]

[view.organizations.columns]
id = "id"
name = "name"
type_code = "type.first().coding.first().code"
active = "active"
city = "address.first().city"
part_of = { path = "partOf", ref = "Organization" }
org_no = "identifier.first().value"
"""


class ViewError(ValueError):
    """A views file is invalid."""


@dataclass(frozen=True)
class Column:
    name: str
    path: str
    ref: str | None = None


@dataclass(frozen=True)
class View:
    name: str
    resource: str
    columns: tuple[Column, ...]
    required: tuple[str, ...] = ()
    ignore: tuple[str, ...] = DEFAULT_IGNORE
    dates: dict[str, str] = field(default_factory=dict)
    codes: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def _tops(self) -> tuple[set[str], set[str]]:
        exact, poly = set(self.ignore), set()
        paths = [c.path for c in self.columns] + list(self.required) + list(self.dates) \
            + list(self.codes)
        for p in paths:
            name, is_poly = first_names(p)
            (poly if is_poly else exact).add(name)
        return exact, poly

    def knows(self, key: str) -> bool:
        exact, poly = self._tops()
        # '_birthDate' holds the id and extensions of the primitive 'birthDate' (FHIR JSON).
        key = key[1:] if key.startswith("_") and len(key) > 1 else key
        if key in exact:
            return True
        return any(key.startswith(p) and len(key) > len(p) and key[len(p)].isupper()
                   for p in poly)


def _path(p: object, where: str) -> str:
    if not isinstance(p, str):
        raise ViewError(f"{where}: a path must be text")
    try:
        compile_path(p)
        first_names(p)
    except PathError as e:
        raise ViewError(f"{where}: {e}") from e
    return p


def _strings(v: object, where: str) -> tuple[str, ...]:
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise ViewError(f"{where} must be a list of text")
    return tuple(v)


def parse_views(text: str) -> dict[str, View]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ViewError(f"not valid TOML: {e}") from e
    raw = data.get("view")
    if not isinstance(raw, dict) or not raw:
        raise ViewError("no [view.NAME] tables found")
    views: dict[str, View] = {}
    for name, body in raw.items():
        where = f"view.{name}"
        if not IDENT.match(name):
            raise ViewError(f"{where}: the view name must be letters, digits and underscores")
        if not isinstance(body, dict):
            raise ViewError(f"{where} must be a table")
        extra = set(body) - VIEW_KEYS
        if extra:
            raise ViewError(f"{where}: unknown key {sorted(extra)[0]!r}")
        res = body.get("resource")
        if res not in SUPPORTED:
            raise ViewError(f"{where}: resource must be one of {', '.join(SUPPORTED)}")
        cols_raw = body.get("columns")
        if not isinstance(cols_raw, dict) or not cols_raw:
            raise ViewError(f"{where}: needs a [columns] table with at least one column")
        cols: list[Column] = []
        for cname, spec in cols_raw.items():
            cw = f"{where}.columns.{cname}"
            if not IDENT.match(cname) or cname == "source":
                raise ViewError(f"{cw}: bad column name")
            if isinstance(spec, str):
                cols.append(Column(cname, _path(spec, cw)))
            elif isinstance(spec, dict) and set(spec) <= {"path", "ref"} and "path" in spec:
                ref = spec.get("ref")
                if ref is not None and ref not in SUPPORTED:
                    raise ViewError(f"{cw}: ref must be one of {', '.join(SUPPORTED)}")
                cols.append(Column(cname, _path(spec["path"], cw), ref))
            else:
                raise ViewError(f"{cw}: use a path string or {{ path = ..., ref = ... }}")
        dates: dict[str, str] = {}
        for p, kind in (body.get("dates") or {}).items():
            if kind not in DATE_KINDS:
                raise ViewError(f"{where}.dates.{p}: kind must be one of {', '.join(DATE_KINDS)}")
            dates[_path(p, f"{where}.dates")] = kind
        codes = {_path(p, f"{where}.codes"): _strings(v, f"{where}.codes.{p}")
                 for p, v in (body.get("codes") or {}).items()}
        required = tuple(_path(p, f"{where}.required")
                         for p in _strings(body.get("required", []), f"{where}.required"))
        ignore = DEFAULT_IGNORE + _strings(body.get("ignore", []), f"{where}.ignore")
        views[name] = View(name, res, tuple(cols), required, ignore, dates, codes)
    return views


def builtin_views() -> dict[str, View]:
    return parse_views(VIEWS_TOML)


def load_views(path: str | Path | None = None) -> dict[str, View]:
    if path is None:
        return builtin_views()
    p = Path(path)
    try:
        return parse_views(p.read_text(encoding="utf-8-sig"))
    except OSError as e:
        raise ViewError(f"cannot read views file {path}: {e.strerror}") from e
