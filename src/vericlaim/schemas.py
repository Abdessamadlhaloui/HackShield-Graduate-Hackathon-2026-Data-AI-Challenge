"""Pydantic v2 data contracts for the VeriClaim offline pipeline."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AttachmentDescriptor(BaseModel):
    """Normalized metadata for a single claim attachment."""

    model_config = ConfigDict(extra="forbid")

    path: str
    resolved_path: str | None = None
    declared_type: str | None = None
    detected_modality: Literal["image", "pdf", "text", "audio", "unknown"] = "unknown"
    extension: str = ""
    exists: bool = False
    readable: bool = False
    status: Literal[
        "ok",
        "missing_attachment",
        "unreadable",
        "unsupported_type",
        "empty",
        "path_escape",
    ] = "ok"
    size_bytes: int | None = None
    sha256: str | None = None
    is_duplicate: bool = False
    warnings: list[str] = Field(default_factory=list)


class NormalizedPolicy(BaseModel):
    """Normalized insurance policy metadata."""

    model_config = ConfigDict(extra="forbid")

    policy_id: str
    product: str = "auto"
    effective_from: date | None = None
    effective_to: date | None = None
    coverage: list[str] = Field(default_factory=list)
    deductible_eur: float = Field(default=0.0, ge=0.0)


class NormalizedClaim(BaseModel):
    """Unified internal representation for both sample-claim and synthetic-dataset inputs."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    domain: Literal["auto"] = "auto"
    declared_at: str | None = None
    incident_date: date | None = None
    incident_type: str = "collision"
    incident_location: str | None = None
    incident_description: str = ""
    estimated_amount_eur: float | None = Field(default=None, ge=0.0)
    reported_by: str = "policyholder"
    policy_id: str | None = None
    policy: NormalizedPolicy | None = None
    attachments: list[AttachmentDescriptor] = Field(default_factory=list)
    source_format: Literal["sample_claim", "synthetic_dataset", "unknown"] = "unknown"


class EvidenceItem(BaseModel):
    """Single structured evidence item inside EvidenceStore."""

    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(pattern=r"^ev-[a-z0-9-]+$")
    source_type: Literal["form", "image", "pdf", "audio", "contract"]
    source_ref: str | None = None
    claim: str
    confidence: float = Field(ge=0.0, le=1.0)
    attributes: dict[str, Any] = Field(default_factory=dict)


class FraudSummary(BaseModel):
    """Fraud section inside EvidenceStore matching contracts/evidence-store.schema.json."""

    model_config = ConfigDict(extra="forbid")

    score: float = Field(ge=0.0, le=1.0)
    signals: list[str] = Field(default_factory=list)


class ConsistencySummary(BaseModel):
    """Consistency section inside EvidenceStore matching contracts/evidence-store.schema.json."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["consistent", "ambiguous", "inconsistent"]
    issues: list[str] = Field(default_factory=list)


class EvidenceStore(BaseModel):
    """Central validated EvidenceStore mirroring contracts/evidence-store.schema.json."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    domain: Literal["auto"] = "auto"
    evidences: list[EvidenceItem] = Field(default_factory=list)
    fraud: FraudSummary
    consistency: ConsistencySummary

    @model_validator(mode="after")
    def validate_unique_evidence_ids(self) -> EvidenceStore:
        """Ensure every evidence_id in evidences is unique."""
        seen: set[str] = set()
        duplicates: list[str] = []
        for item in self.evidences:
            if item.evidence_id in seen:
                duplicates.append(item.evidence_id)
            seen.add(item.evidence_id)
        if duplicates:
            raise ValueError(f"Duplicate evidence_id values: {sorted(set(duplicates))}")
        return self


class PolicyClause(BaseModel):
    """Parsed policy contract clause (e.g., C-01..C-05)."""

    model_config = ConfigDict(extra="forbid")

    clause_id: str
    heading: str
    text: str
    source_location: str
    keywords: list[str] = Field(default_factory=list)


class RetrievedClause(BaseModel):
    """Policy clause paired with separate retrieval score and applicability flag."""

    model_config = ConfigDict(extra="forbid")

    clause: PolicyClause
    retrieval_score: float = Field(ge=0.0, le=1.0)
    applicable: bool
    reason: str


class PolicyFacts(BaseModel):
    """Deterministic policy applicability facts passed to the blind arbitrator."""

    model_config = ConfigDict(extra="forbid")

    policy_id: str
    is_active_on_incident_date: bool | None = None
    has_collision_coverage: bool = False
    has_unknown_coverage: bool = False
    is_excluded_cause: bool = False
    excluded_reason: str | None = None
    covered_perils: list[str] = Field(default_factory=list)
    deductible_eur: float = Field(default=0.0, ge=0.0)
    notes: list[str] = Field(default_factory=list)


class ConsistencyIssue(BaseModel):
    """Detailed cross-modal consistency finding."""

    model_config = ConfigDict(extra="forbid")

    issue_id: str
    field: str
    evidence_ids: list[str] = Field(default_factory=list)
    values: dict[str, Any] = Field(default_factory=dict)
    comparison_rule: str
    severity: Literal["low", "medium", "high"]
    kind: Literal[
        "material_contradiction",
        "missing_evidence",
        "low_confidence",
        "expected_variation",
    ]
    handling_recommendation: str
    message: str


class ConsistencyReport(BaseModel):
    """Structured output of the deterministic consistency auditor."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["consistent", "ambiguous", "inconsistent"]
    issues: list[ConsistencyIssue] = Field(default_factory=list)
    issue_messages: list[str] = Field(default_factory=list)
    missing_mandatory_evidence: bool = False


class FraudSignal(BaseModel):
    """Named heuristic fraud risk indicator."""

    model_config = ConfigDict(extra="forbid")

    signal_id: str
    strength: float = Field(ge=0.0, le=1.0)
    weight: float = Field(ge=0.0, le=1.0)
    contribution: float = Field(ge=0.0, le=1.0)
    severity: Literal["low", "medium", "high"]
    evidence_ids: list[str] = Field(default_factory=list)
    reason: str
    false_positive_risk: str


class FraudAssessment(BaseModel):
    """Rule-based heuristic fraud assessment (never a calibrated probability)."""

    model_config = ConfigDict(extra="forbid")

    score: float = Field(ge=0.0, le=1.0)
    risk_band: Literal["low", "review", "high", "unknown"]
    score_type: Literal["heuristic_not_calibrated_probability"] = (
        "heuristic_not_calibrated_probability"
    )
    signals: list[FraudSignal] = Field(default_factory=list)
    signal_messages: list[str] = Field(default_factory=list)
    weights_used: dict[str, float] = Field(default_factory=dict)


class CitationBundle(BaseModel):
    """Structured citations separated into evidence IDs and policy clause IDs."""

    model_config = ConfigDict(extra="forbid")

    evidence_ids: list[str] = Field(default_factory=list)
    clause_ids: list[str] = Field(default_factory=list)
    unrecognized_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def coerce_list_to_bundle(cls, value: Any) -> Any:
        """Allow passing a flat list[str] of ev-* and C-* IDs for convenience."""
        if isinstance(value, list):
            ev_ids: list[str] = []
            cl_ids: list[str] = []
            other_ids: list[str] = []
            for item in value:
                if isinstance(item, str) and item.startswith("ev-"):
                    ev_ids.append(item)
                elif isinstance(item, str) and item.startswith("C-"):
                    cl_ids.append(item)
                else:
                    other_ids.append(str(item))
            return {
                "evidence_ids": ev_ids,
                "clause_ids": cl_ids,
                "unrecognized_ids": other_ids,
            }
        return value


class ClaimDecision(BaseModel):
    """Final arbitrator decision output aligned with RESULTS_EXPECTATIONS."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    decision: Literal["covered", "not_covered", "undetermined"]
    route: Literal["automatic", "human_review", "fraud_review"]
    needs_human_review: bool
    fraud_score: float = Field(ge=0.0, le=1.0)
    fraud_band: Literal["low", "review", "high", "unknown"] = "low"
    fraud_score_type: Literal["heuristic_not_calibrated_probability"] = (
        "heuristic_not_calibrated_probability"
    )
    fraud_signals: list[str] = Field(default_factory=list)
    eligible_amount_eur: float | None = Field(default=None, ge=0.0)
    citations: CitationBundle = Field(default_factory=CitationBundle)
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str
    missing_information: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    draft_letter: str = ""


class PipelineResult(BaseModel):
    """End-to-end deterministic orchestrator output."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    evidence_store: EvidenceStore | None = None
    decision: ClaimDecision | None = None
    errors: list[dict[str, Any]] = Field(default_factory=list)
    stage_timings_ms: dict[str, float] = Field(default_factory=dict)
    status: Literal["completed", "completed_with_errors", "failed"] = "completed"
