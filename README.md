# fhir-flat

[![ci](https://github.com/chasebuilds/fhir-flat/actions/workflows/ci.yml/badge.svg)](https://github.com/chasebuilds/fhir-flat/actions) ![python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue) ![license MIT](https://img.shields.io/badge/license-MIT-green)

A flattener and quality checker for FHIR R4-style JSON. Point it at a bundle (collection or
transaction), a single resource, or a folder of NDJSON bulk-export files and it turns Patient,
Encounter, Observation, Condition, MedicationRequest, Practitioner and Organization resources
into tidy CSV tables, one per view. The views are TOML files you can edit: each column is a
simple FHIRPath-like path (dotted names, `[n]`, `first()`, `where(system='...')`,
`extension('url')`, `value[x]`). References are resolved (`Patient/p1`, absolute URLs, contained
`#id`, and `urn:uuid` in transaction bundles), sixteen rules `FF001` to `FF016` say what is
wrong and where, and a completeness report gives the fill rate, distinct values and top codes
by system for every column. It also writes a JSON summary and a self-contained HTML report with
a viewer that highlights the bad element in one flagged resource.

**Who it's for:** data analysts, integration engineers and health data teams who receive FHIR
JSON or bulk exports and want to see what is wrong with a file, and what a first analysis table
looks like, before the data goes into a warehouse.

**All data in this repository is synthetic.** The demo files come from a seeded generator in the
repo. They describe no real patient, facility or encounter, and no protected health information
(PHI) is used, stored or needed. Names such as "Alpha Testpatient", medical record numbers such
as "TM100017", the organizations and every result value are invented, and every system URL is
under example.org. The codes (such as `2951-2` or `c-htn`) are plain sample codes in made-up
systems, not a terminology reference. Do not put real resources into the demo folders, an issue
or a pull request.

**Scope.** This is "FHIR R4-style" and built from general knowledge of the format, not from the
specification's text. It is not a validator certified against the official specification or any
profile, and it makes no US Core conformance claims. It does not replace a real validator. The
built-in views and allowed-code lists are small approximations meant to be edited for your own data.

![Overview of the fhir-flat report, light theme](docs/overview-light.png)

![Resource viewer with the flagged element highlighted, dark theme](docs/viewer-dark.png)

[Live example report](https://chasebuilds.github.io/fhir-flat/example-report.html) (the committed demo, rendered from synthetic data).

## What it answers

Numbers below are from the committed synthetic demo (7 files: 2 bundles, 4 NDJSON files and 1 truncated JSON file).

- How clean is a feed? 390 resources in 7 files hold 388 flattenable rows (2 have an unknown type); 341 resources are clean and 49 carry at least one finding or an unmapped element (`FF015` is reported once per path, so the other resources that carry the same path count as flagged too). There are 48 findings (35 error, 13 warning), and every rule fires exactly the number of times the generator planted it.
- Do the references hold together? 4 references dangle: an encounter to a missing patient, an observation to a missing encounter, a medication request to a missing practitioner and a `urn:uuid` in the transaction bundle. 72 of 74 encounters resolve to a patient, and 207 of 208 observations resolve to a patient and 207 to an encounter.
- Which dates cannot be trusted? 4 are the wrong shape and 3 cannot exist on a calendar; 2 encounters end before they start, 3 observations are dated before the patient was born and 2 encounters start after the patient died.
- How complete is each table? Of 42 patient rows 41 have a birth date and 40 an MRN, and the ethnicity extension fills 19 (45%). Of 208 observations 175 carry a number and 33 a string; no observation uses a coded value, so that column is 0%.
- Did the shape change? 2 paths appear that the views do not map: `Patient.favouriteColor` in 3 resources and `Observation.deviceNote` in 2, each reported once with its count.
- What do the results look like? 175 observations are numeric; senders flagged 94 of them high or low, and sodium is flagged most often (17 results, of 23 sodium results). The generator sets these flag rates, so they describe the demo, not any real population.

- Stdlib only at runtime (Python 3.11+). No dependencies.
- Outputs: CSV per view, JSON summary, text report, and a self-contained HTML report with inline SVG charts and tabs, light and dark themes (no CDN, no external assets, no chart library).
- Rules are labelled `FF001` to `FF016` so a finding can be cited, filtered and tracked.
- Everything is deterministic: the data generator is seeded and every check is plain code.
- Related: [hl7-lint](https://github.com/chasebuilds/hl7-lint), an HL7 v2 validator and flattener,
  and [readmit-lab](https://github.com/chasebuilds/readmit-lab), a hospital readmissions
  analyzer, built the same way.

## Quickstart

```text
pip install -e ".[dev]"
fhir-flat demo examples/demo
fhir-flat check examples/demo
fhir-flat check examples/demo --rule FF005
fhir-flat report examples/demo --format html -o report.html
fhir-flat flatten examples/demo --view observations
fhir-flat flatten examples/demo -o tables
fhir-flat completeness examples/demo
fhir-flat drift examples/demo
fhir-flat eval examples/demo/Patient.ndjson "name.first().family"
fhir-flat rules
fhir-flat views
```

`check` prints the findings as CSV and exits 1 if any is an error (0 for warnings only, 2 for a
problem with the input or the views file). `--views FILE` swaps the built-in views for your own.

## Input

A path to one `.json` or `.ndjson` file, or a folder (every `.json` and `.ndjson` in it, by
name, not recursive).

- A `.json` file may be a Bundle (every `entry.resource` is read), one resource, or an array of either.
- A `.ndjson` file has one JSON object per line; blank lines are skipped. A line may itself be a Bundle.
- A file or line that does not parse is reported as `FF001` with its position and the rest is still read.
- A bulk-export style name such as `Patient.ndjson` or `Observation.2.ndjson` says which type its lines should be; a different type is `FF016`.
- A resource in a transaction bundle with no `id` but a `urn:uuid` full URL uses the uuid as its id.
- Bytes are read as UTF-8 (a BOM is accepted).

## Path syntax

| Step | Meaning |
| --- | --- |
| `a.b.c` | child elements; arrays are flattened |
| `a[2]` | the third result of that step |
| `value[x]` | a choice element: `valueQuantity`, `valueString`, ... |
| `first()`, `last()` | one result |
| `count()`, `exists()`, `empty()` | a number or true/false |
| `where(system='u')` | keep objects whose child equals the text (also `!=`, numbers, `true`, `false`) |
| `extension('url')` | extension objects with that url |

Several values in one cell are joined with `;`. An object value becomes compact JSON. A column
written as `{ path = "subject", ref = "Patient" }` holds the id the reference resolves to.

## Views file

`fhir-flat views` prints the built-in views. Edit them and pass the file with `--views`.
`required` paths must be present (`FF006`), `dates` gives the kind of each date path (`FF007`,
`FF008`), `codes` lists allowed codes (`FF011`), and `ignore` lists top-level elements to accept
without calling them drift (`FF015`).

```toml
# fhir-flat views. Edit and pass with --views.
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
```

## Rules

| Rule | Severity | What it means |
| --- | --- | --- |
| FF001 | error | JSON could not be parsed |
| FF002 | error | Resource has no id |
| FF003 | error | Duplicate id within resource type |
| FF004 | error | Unknown resourceType |
| FF005 | error | Reference does not resolve |
| FF006 | error | Required element missing |
| FF007 | error | Date or time format wrong |
| FF008 | error | Date or time value invalid |
| FF009 | warning | Coding without system |
| FF010 | warning | Quantity value without unit |
| FF011 | error | Code not in the allowed list |
| FF012 | error | Encounter ends before it starts |
| FF013 | error | Observation dated before the patient was born |
| FF014 | warning | Encounter starts after the patient's death |
| FF015 | warning | Element not mapped by the view (schema drift) |
| FF016 | warning | NDJSON line type does not match the file name |

Errors make `check` exit 1. Each finding carries the file, where in it (`entry[3]` or `line 12`),
the resource type and id, the element path and a pointer, so the viewer can highlight it.

## Hand-worked examples

- A path: `identifier.where(system='http://example.org/fhir/mrn').first().value` on a patient gives
  its MRN, and `value[x].unit` finds the unit under whichever `value` element the observation has.
- A date that is the wrong shape and one that is the wrong value: `03/14/1985` is `FF007`
  (not a FHIR date), `1990-02-30` is `FF008` (February 1990 has 28 days).
- A time without a zone: `2026-01-01T10:00:00` is `FF007` as an instant, because FHIR wants the zone.
- A `urn:uuid:` reference resolves only inside the bundle that holds its full URL; the same text from another bundle is `FF005`.
- An encounter whose `period.end` is before its `period.start` is one `FF012` finding on `period.end`.
- A `favouriteColor` element on 3 patients is one `FF015` finding that says 3 resources.

## Sample output

<!-- sample-start -->
```text
fhir-flat 0.1.0 report
7 files, 2 bundles, 390 resources
388 rows in 7 views: patients 42, encounters 74, observations 208, conditions 30, medication_requests 25, practitioners 6, organizations 3
48 issues (35 error, 13 warning) in 49 resources; 341 resources clean
resource types: (unknown) 2, Condition 30, Encounter 74, MedicationRequest 25, Observation 208, Organization 3, Patient 42, Practitioner 6

rule   sev      count  title
FF001  error        2  JSON could not be parsed
FF002  error        2  Resource has no id
FF003  error        3  Duplicate id within resource type
```
<!-- sample-end -->

## Development

```text
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m pytest
.venv/Scripts/python -m ruff check .
```

The suite has 1,189 tests: the path engine with its edge cases and errors, the date checks, the
views loader, every rule with passing and failing inputs, reference resolution, flattening,
completeness, the seeded generator at several seeds, the CLI, byte-for-byte checks of every file
in `examples/`, the HTML report, and repository hygiene. `python -m fhir_flat demo examples/demo`
regenerates the examples; a test fails if they drift.

## Honest limits

- FHIR R4-style only: no profiles, no terminology validation, no cardinality or type checks beyond the rules above. Do not treat a clean run as conformance.
- The paths are a small subset of FHIRPath: no arithmetic, no `and`/`or`, no `select`, no functions beyond the table above.
- Drift is checked at the top level of each resource only; nested unknown elements are not reported.
- `FF005` and the cross-resource rules (`FF013`, `FF014`) look inside the files you give it, so a reference to a resource in an export you did not load is reported as dangling.
- Resource types outside the seven supported ones are counted but not flattened or checked. `FF004` uses a built-in list of R4 type names written from memory.
- Partial dates cover a range (`2026-01` is all of January), and `FF012`, `FF013` and `FF014` fire only when the order holds for every moment both values can mean. When only one of the two has a zone, the zoneless one is widened by 14 hours each way; two zoneless values are read in the same zone.
- A column such as `code.coding.first().code` takes the first coding of a CodeableConcept, in the order the sender wrote them; a second coding (another system for the same concept) is not in the table. Edit the view with `where(system='...')` to pick one system.
- `modifierExtension` is accepted without being read. A resource that carries one may mean something different from its flattened row; check those by hand.
- `FF003` flags a repeated id, but both copies stay in the table, and `meta.versionId` is not used to pick the newest. A history bundle or two exports of the same resource will show double rows.
- An absolute reference such as `http://example.org/fhir/Patient/p1` is matched on its last `Patient/p1` only; the server base is not compared. A conditional reference (`Patient?identifier=...`) is reported as `FF005`.
- It reads files; it does not call a server, and there is no network code.

## License

MIT. See `LICENSE`.
