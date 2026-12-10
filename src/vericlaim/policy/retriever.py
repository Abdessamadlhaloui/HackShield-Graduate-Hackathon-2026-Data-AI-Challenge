"""Deterministic policy applicability evaluator and clause retriever."""

from __future__ import annotations

import re

from vericlaim.policy.clause_loader import COVERAGE_ALIAS_MAP, normalize_coverage_name
from vericlaim.schemas import (
    NormalizedClaim,
    NormalizedPolicy,
    PolicyClause,
    PolicyFacts,
    RetrievedClause,
)


def evaluate_policy_facts(
    claim: NormalizedClaim,
    policy: NormalizedPolicy | None,
) -> PolicyFacts:
    """Compute deterministic policy applicability facts from normalized claim and policy."""
    if policy is None:
        return PolicyFacts(
            policy_id=claim.policy_id or "UNKNOWN",
            is_active_on_incident_date=None,
            has_collision_coverage=False,
            is_excluded_cause=False,
            notes=["No policy metadata available."],
        )

    known_canonical = set(COVERAGE_ALIAS_MAP.values())
    normalized_coverages = [normalize_coverage_name(c) for c in policy.coverage]
    has_collision = "collision_damage" in normalized_coverages
    has_unknown = any(cov not in known_canonical for cov in normalized_coverages)
    notes: list[str] = []

    is_active: bool | None = None
    if policy.effective_from is not None and policy.effective_to is not None and claim.incident_date is not None:
        is_active = policy.effective_from <= claim.incident_date <= policy.effective_to
        if not is_active:
            notes.append(
                f"Incident date {claim.incident_date.isoformat()} outside effective range "
                f"[{policy.effective_from.isoformat()}, {policy.effective_to.isoformat()}]."
            )
    else:
        notes.append("Policy effective dates not specified; active-date check skipped.")

    inc_type = claim.incident_type.strip().lower()
    desc_lower = claim.incident_description.lower()
    is_mechanical = inc_type in ("mechanical_failure", "panne_mecanique") or (
        "mechanical" in inc_type or ("engine failure" in desc_lower and "without a collision" in desc_lower)
    )
    excluded_reason: str | None = None
    if is_mechanical:
        excluded_reason = "Mechanical failure without an insured collision is excluded."
        notes.append(excluded_reason)

    if not has_collision:
        notes.append(f"Policy {policy.policy_id} does not include collision_damage coverage.")

    return PolicyFacts(
        policy_id=policy.policy_id,
        is_active_on_incident_date=is_active,
        has_collision_coverage=has_collision,
        has_unknown_coverage=has_unknown,
        is_excluded_cause=is_mechanical,
        excluded_reason=excluded_reason,
        covered_perils=normalized_coverages,
        deductible_eur=policy.deductible_eur,
        notes=notes,
    )


def _keyword_score(query_tokens: set[str], clause: PolicyClause) -> float:
    if not query_tokens or not clause.keywords:
        return 0.0
    clause_tokens = set(clause.keywords)
    overlap = len(query_tokens & clause_tokens)
    return round(min(1.0, overlap / max(3, len(query_tokens))), 3)


def retrieve_policy_clauses(
    clauses: list[PolicyClause],
    policy_facts: PolicyFacts,
    incident_type: str,
    incident_description: str = "",
    missing_mandatory_evidence: bool = False,
    has_contradictions: bool = False,
) -> list[RetrievedClause]:
    """Retrieve and evaluate policy clauses deterministically.

    Keeps retrieval_score (keyword relevance) strictly separate from applicability.
    """
    query_tokens = set(
        re.findall(r"[a-z0-9_]{3,}", f"{incident_type} {incident_description}".lower())
    )
    inc_lower = incident_type.strip().lower()
    is_collision_claim = (
        inc_lower in ("collision", "accrochage", "choc", "car_crash", "fender_bender")
        or "collision" in incident_description.lower()
        or "accrochage" in incident_description.lower()
    )

    results: list[RetrievedClause] = []
    for clause in clauses:
        kw_score = _keyword_score(query_tokens, clause)
        applicable = False
        reason = "Not triggered by current claim facts."

        if clause.clause_id == "C-01":
            if is_collision_claim and policy_facts.has_collision_coverage and not policy_facts.is_excluded_cause:
                applicable = not missing_mandatory_evidence
                if missing_mandatory_evidence:
                    reason = "Collision reported under active collision_damage coverage, but mandatory damage/estimate evidence is missing (deferred to C-03)."
                else:
                    reason = "Collision incident with collision_damage coverage active."
            elif not policy_facts.has_collision_coverage:
                reason = "Policy lacks collision_damage coverage."
        elif clause.clause_id == "C-02":
            if policy_facts.is_excluded_cause:
                applicable = True
                reason = "Mechanical failure without an insured collision is excluded."
        elif clause.clause_id == "C-03":
            if missing_mandatory_evidence:
                applicable = True
                reason = "Mandatory supporting damage/repair evidence is missing; human review required without implying fraud."
        elif clause.clause_id == "C-04":
            if has_contradictions:
                applicable = True
                reason = "Material contradictions detected across date, estimate amount, or damage description; fraud review required."
        elif clause.clause_id == "C-05":
            if (
                is_collision_claim
                and policy_facts.has_collision_coverage
                and not policy_facts.is_excluded_cause
                and not missing_mandatory_evidence
                and not has_contradictions
                and policy_facts.is_active_on_incident_date is not False
            ):
                applicable = True
                reason = f"Covered collision accepted; deductible of {policy_facts.deductible_eur:.2f} EUR applies."

        results.append(
            RetrievedClause(
                clause=clause,
                retrieval_score=kw_score,
                applicable=applicable,
                reason=reason,
            )
        )

    results.sort(key=lambda rc: (not rc.applicable, -rc.retrieval_score, rc.clause.clause_id))
    return results
