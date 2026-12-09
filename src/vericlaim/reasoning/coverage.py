"""Deterministic coverage eligibility and deductible calculation (EvidenceStore-only)."""

from __future__ import annotations

from dataclasses import dataclass, field

from vericlaim.schemas import (
    ConsistencyReport,
    EvidenceStore,
    PolicyClause,
    PolicyFacts,
)


@dataclass(frozen=True)
class CoverageAssessment:
    """Intermediate coverage facts derived strictly from EvidenceStore and PolicyFacts."""

    is_excluded: bool
    estimate_amount_eur: float | None
    eligible_amount_eur: float | None
    cited_evidence_ids: list[str] = field(default_factory=list)
    cited_clause_ids: list[str] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


def assess_coverage(
    store: EvidenceStore,
    clauses: list[PolicyClause],
    policy_facts: PolicyFacts,
    consistency: ConsistencyReport,
) -> CoverageAssessment:
    """Assess coverage eligibility and deductible math using validated EvidenceStore only."""
    ev_ids = [ev.evidence_id for ev in store.evidences]
    estimate_amount: float | None = None
    for ev in store.evidences:
        if ev.evidence_id.startswith("ev-pdf-estimate-amount") and "amount_eur" in ev.attributes:
            estimate_amount = float(ev.attributes["amount_eur"])
            break

    limitations: list[str] = []
    for ev in store.evidences:
        lim = ev.attributes.get("limitations")
        if isinstance(lim, str) and lim and lim not in limitations:
            limitations.append(lim)

    missing_info = [
        issue.message for issue in consistency.issues if issue.kind == "missing_evidence"
    ]

    is_excluded = policy_facts.is_excluded_cause or not policy_facts.has_collision_coverage

    # Select applicable clause IDs deterministically
    clause_ids: list[str] = []
    if is_excluded:
        if policy_facts.is_excluded_cause:
            clause_ids.append("C-02")
        else:
            clause_ids.append("C-01")
    elif consistency.status == "inconsistent":
        clause_ids.extend(["C-01", "C-04"])
    elif consistency.missing_mandatory_evidence or consistency.status == "ambiguous":
        clause_ids.append("C-03")
    else:
        clause_ids.extend(["C-01", "C-05"])

    # Keep only unique clause IDs in deterministic order
    clause_ids = list(dict.fromkeys(clause_ids))

    # Eligible amount is computed ONLY when coverage is not excluded and consistency is clean
    eligible_amount: float | None = None
    if (
        not is_excluded
        and consistency.status == "consistent"
        and policy_facts.is_active_on_incident_date is not False
        and estimate_amount is not None
    ):
        eligible_amount = round(max(0.0, estimate_amount - policy_facts.deductible_eur), 2)

    return CoverageAssessment(
        is_excluded=is_excluded,
        estimate_amount_eur=estimate_amount,
        eligible_amount_eur=eligible_amount,
        cited_evidence_ids=ev_ids,
        cited_clause_ids=clause_ids,
        missing_information=missing_info,
        limitations=limitations,
    )
