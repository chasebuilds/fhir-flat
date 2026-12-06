"""Data classes shared across the package, plus the resource type lists."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fhir_flat.rules import RULES

SUPPORTED = ("Patient", "Encounter", "Observation", "Condition", "MedicationRequest",
             "Practitioner", "Organization")

KNOWN_TYPES = frozenset("""
Account ActivityDefinition AdverseEvent AllergyIntolerance Appointment AppointmentResponse
AuditEvent Basic Binary BiologicallyDerivedProduct BodyStructure Bundle CapabilityStatement
CarePlan CareTeam CatalogEntry ChargeItem ChargeItemDefinition Claim ClaimResponse
ClinicalImpression CodeSystem Communication CommunicationRequest CompartmentDefinition
Composition ConceptMap Condition Consent Contract Coverage CoverageEligibilityRequest
CoverageEligibilityResponse DetectedIssue Device DeviceDefinition DeviceMetric DeviceRequest
DeviceUseStatement DiagnosticReport DocumentManifest DocumentReference EffectEvidenceSynthesis
Encounter Endpoint EnrollmentRequest EnrollmentResponse EpisodeOfCare EventDefinition Evidence
EvidenceVariable ExampleScenario ExplanationOfBenefit FamilyMemberHistory Flag Goal
GraphDefinition Group GuidanceResponse HealthcareService ImagingStudy Immunization
ImmunizationEvaluation ImmunizationRecommendation ImplementationGuide InsurancePlan Invoice
Library Linkage List Location Measure MeasureReport Media Medication MedicationAdministration
MedicationDispense MedicationKnowledge MedicationRequest MedicationStatement MedicinalProduct
MessageDefinition MessageHeader MolecularSequence NamingSystem NutritionOrder Observation
ObservationDefinition OperationDefinition OperationOutcome Organization OrganizationAffiliation
Parameters Patient PaymentNotice PaymentReconciliation Person PlanDefinition Practitioner
PractitionerRole Procedure Provenance Questionnaire QuestionnaireResponse RelatedPerson
RequestGroup ResearchDefinition ResearchElementDefinition ResearchStudy ResearchSubject
RiskAssessment RiskEvidenceSynthesis Schedule SearchParameter ServiceRequest Slot Specimen
SpecimenDefinition StructureDefinition StructureMap Subscription Substance SupplyDelivery
SupplyRequest Task TerminologyCapabilities TestReport TestScript ValueSet VerificationResult
VisionPrescription
""".split())

Ptr = tuple[Any, ...]


@dataclass
class Item:
    """One resource as read from a file, with where it came from."""

    resource: Any
    file: str
    where: str = ""
    bundle: int | None = None
    full_url: str = ""
    order: int = 0

    @property
    def rtype(self) -> str:
        rt = self.resource.get("resourceType") if isinstance(self.resource, dict) else None
        return rt if isinstance(rt, str) else ""

    @property
    def eid(self) -> str:
        rid = self.resource.get("id") if isinstance(self.resource, dict) else None
        if isinstance(rid, str) and rid.strip():
            return rid
        if self.full_url.startswith("urn:uuid:"):
            return self.full_url[len("urn:uuid:"):]
        return ""

    @property
    def key(self) -> tuple[str, str]:
        return (self.file, self.where)


@dataclass(frozen=True)
class Issue:
    rule: str
    file: str
    where: str
    rtype: str
    rid: str
    path: str
    text: str
    ptr: Ptr = ()
    missing: bool = False

    @property
    def severity(self) -> str:
        return RULES[self.rule].severity

    @property
    def key(self) -> tuple[str, str]:
        return (self.file, self.where)


def display_path(rtype: str, ptr: Ptr) -> str:
    out = rtype
    for p in ptr:
        out += f"[{p}]" if isinstance(p, int) else f".{p}"
    return out
