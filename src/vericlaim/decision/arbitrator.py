"""Blind arbitrator: consumes ONLY validated EvidenceStore and policy facts.

Never accepts file paths, raw bytes, or claim directories.
"""

from __future__ import annotations

from vericlaim.config import VeriClaimConfig
from vericlaim.decision.router import determine_route
from vericlaim.evidence.citation_validator import validate_citations
from vericlaim.reasoning.coverage import assess_coverage
from vericlaim.schemas import (
    CitationBundle,
    ClaimDecision,
    ConsistencyReport,
    EvidenceStore,
    FraudAssessment,
    PolicyClause,
    PolicyFacts,
)


def _compute_decision_confidence(
    store: EvidenceStore,
    consistency: ConsistencyReport,
) -> float:
    """Compute documented decision confidence from EvidenceStore confidences.

    Formula: mean(ev.confidence for ev in store.evidences) * status_factor
    where status_factor = 1.0 (consistent), 0.75 (ambiguous), 0.60 (inconsistent).
    """
    if not store.evidences:
        return 0.0
    mean_conf = sum(ev.confidence for ev in store.evidences) / len(store.evidences)
    factor_map = {
        "consistent": 1.0,
        "ambiguous": 0.75,
        "inconsistent": 0.60,
    }
    factor = factor_map.get(consistency.status, 0.75)
    return round(min(1.0, max(0.0, mean_conf * factor)), 4)


def arbitrate(
    store: EvidenceStore,
    clauses: list[PolicyClause],
    policy_facts: PolicyFacts,
    consistency: ConsistencyReport,
    fraud: FraudAssessment,
    config: VeriClaimConfig | None = None,
) -> ClaimDecision:
    """Render a deterministic, citation-verified ClaimDecision from validated facts only."""
    cfg = config or VeriClaimConfig()

    # Rule 1: Invalid store guard
    if store is None or store.domain != "auto" or not store.evidences:
        claim_id = store.claim_id if store is not None else "UNKNOWN"
        return ClaimDecision(
            claim_id=claim_id,
            decision="undetermined",
            route="human_review",
            needs_human_review=True,
            fraud_score=fraud.score,
            fraud_band=fraud.risk_band,
            fraud_score_type=fraud.score_type,
            fraud_signals=list(fraud.signal_messages),
            eligible_amount_eur=None,
            citations=CitationBundle(evidence_ids=[], clause_ids=[]),
            confidence=0.0,
            explanation="schema_invalid: EvidenceStore is missing or contains no validated evidences; routed to human_review.",
            missing_information=["Validated EvidenceStore evidences"],
            limitations=["Arbitration halted due to missing or invalid EvidenceStore."],
        )

    cov = assess_coverage(store, clauses, policy_facts, consistency)
    confidence = _compute_decision_confidence(store, consistency)

    # Ordered deterministic decision rules:
    # Rule 3 (high-fraud material contradictions) & Rule 2 (missing/ambiguous/inconsistent)
    if consistency.status == "inconsistent" and fraud.risk_band == "high":
        decision_status = "undetermined"
        route, needs_review = determine_route(decision_status, consistency, fraud, cfg)
        eligible = None
        explanation = (
            f"Material contradictions detected ({'; '.join(consistency.issue_messages)}) with "
            f"high heuristic fraud risk ({fraud.score:.2f}, not proof of fraud). "
            f"Routed to fraud_review citing evidences {cov.cited_evidence_ids} and clauses {cov.cited_clause_ids}."
        )
    elif (
        consistency.missing_mandatory_evidence
        or consistency.status in ("ambiguous", "inconsistent")
        or confidence < cfg.min_decision_confidence
        or fraud.risk_band in ("review", "high", "unknown")
        or (policy_facts.has_unknown_coverage and not policy_facts.has_collision_coverage and not policy_facts.is_excluded_cause)
    ):
        decision_status = "undetermined"
        route, needs_review = determine_route(decision_status, consistency, fraud, cfg)
        eligible = None
        explanation = (
            f"Automated decision withheld (consistency={consistency.status}, fraud_band={fraud.risk_band}). "
            f"Routed to {route} citing evidences {cov.cited_evidence_ids} and clauses {cov.cited_clause_ids}."
        )
    # Rule 4: Exclusion clause applies (e.g. mechanical_failure, no collision coverage)
    elif cov.is_excluded or policy_facts.is_active_on_incident_date is False:
        decision_status = "not_covered"
        route, needs_review = determine_route(decision_status, consistency, fraud, cfg)
        eligible = None
        reason_detail = policy_facts.excluded_reason or "Policy coverage/effective dates do not cover this incident."
        explanation = (
            f"Claim is not_covered: {reason_detail} "
            f"Cited evidences {cov.cited_evidence_ids} and clauses {cov.cited_clause_ids}."
        )
    # Rule 5: Coverage supported & all checks pass
    elif cov.estimate_amount_eur is not None:
        decision_status = "covered"
        route, needs_review = determine_route(decision_status, consistency, fraud, cfg)
        eligible = cov.eligible_amount_eur
        explanation = (
            f"Collision covered under policy {policy_facts.policy_id}. "
            f"Estimate {cov.estimate_amount_eur:.2f} EUR minus deductible {policy_facts.deductible_eur:.2f} EUR "
            f"= {eligible:.2f} EUR eligible. Cited evidences {cov.cited_evidence_ids} and clauses {cov.cited_clause_ids}."
        )
    else:
        decision_status = "undetermined"
        route = "human_review"
        needs_review = True
        eligible = None
        explanation = (
            f"Missing repair estimate amount; routed to human_review citing "
            f"evidences {cov.cited_evidence_ids} and clauses {cov.cited_clause_ids}."
        )

    # Mandatory citation validation before returning
    ok, cit_errors = validate_citations(
        cov.cited_evidence_ids,
        cov.cited_clause_ids,
        store,
        clauses,
    )
    if not ok:
        err_msgs = "; ".join(e.message for e in cit_errors)
        return ClaimDecision(
            claim_id=store.claim_id,
            decision="undetermined",
            route="human_review",
            needs_human_review=True,
            fraud_score=fraud.score,
            fraud_band=fraud.risk_band,
            fraud_score_type=fraud.score_type,
            fraud_signals=list(fraud.signal_messages),
            eligible_amount_eur=None,
            citations=CitationBundle(evidence_ids=[], clause_ids=[]),
            confidence=0.0,
            explanation=f"citation_invalid fallback to human_review: {err_msgs}",
            missing_information=cov.missing_information,
            limitations=cov.limitations + ["Citation validation failed; invalid citations rejected."],
        )

    return ClaimDecision(
        claim_id=store.claim_id,
        decision=decision_status,  # type: ignore[arg-type]
        route=route,
        needs_human_review=needs_review,
        fraud_score=fraud.score,
        fraud_band=fraud.risk_band,
        fraud_score_type=fraud.score_type,
        fraud_signals=list(fraud.signal_messages),
        eligible_amount_eur=eligible,
        citations=CitationBundle(
            evidence_ids=cov.cited_evidence_ids,
            clause_ids=cov.cited_clause_ids,
        ),
        confidence=confidence,
        explanation=explanation,
        missing_information=cov.missing_information,
        limitations=cov.limitations,
    )
