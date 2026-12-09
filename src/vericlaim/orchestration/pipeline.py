"""Deterministic end-to-end pipeline orchestrator for VeriClaim."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from vericlaim.config import VeriClaimConfig
from vericlaim.decision.arbitrator import arbitrate
from vericlaim.errors import ErrorState, PipelineError
from vericlaim.evidence.citation_validator import validate_decision_citations
from vericlaim.evidence.store import build_evidence_store, save_evidence_store
from vericlaim.extractors.document_extractor import extract_document_evidences
from vericlaim.extractors.form_extractor import extract_form_and_policy_evidences
from vericlaim.extractors.image_extractor import extract_image_evidences
from vericlaim.fraud.scorer import score_fraud_risk
from vericlaim.ingestion.loader import load_claim
from vericlaim.policy.clause_loader import parse_policy_clauses
from vericlaim.policy.retriever import evaluate_policy_facts, retrieve_policy_clauses
from vericlaim.reasoning.consistency import audit_consistency
from vericlaim.reporting.exporter import build_draft_letter
from vericlaim.schemas import (
    CitationBundle,
    ClaimDecision,
    ConsistencySummary,
    EvidenceItem,
    FraudSummary,
    PipelineResult,
)


def _elapsed_ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000.0, 3)


def run_claim_pipeline(
    claim_ref: Path | str,
    claim_id: str | None = None,
    policies_path: Path | None = None,
    contract_path: Path | None = None,
    evidence_store_dir: Path | None = None,
    config: VeriClaimConfig | None = None,
) -> PipelineResult:
    """Execute the fixed deterministic VeriClaim pipeline on a single claim dossier."""
    cfg = config or VeriClaimConfig.from_env()
    timings: dict[str, float] = {}
    errors: list[PipelineError] = []

    # 1. Load & validate
    t0 = time.perf_counter()
    try:
        claim, policy, ing_errors = load_claim(
            claim_ref,
            claim_id=claim_id,
            policies_path=policies_path,
        )
        errors.extend(ing_errors)
    except Exception as exc:
        timings["load_and_validate"] = _elapsed_ms(t0)
        err = PipelineError(
            code=ErrorState.INVALID_INPUT,
            stage="load_and_validate",
            message=f"Unexpected error loading claim: {exc}",
        )
        return PipelineResult(
            claim_id=claim_id or "UNKNOWN",
            errors=[err.to_dict()],
            stage_timings_ms=timings,
            status="failed",
        )
    timings["load_and_validate"] = _elapsed_ms(t0)

    if claim is None:
        return PipelineResult(
            claim_id=claim_id or "UNKNOWN",
            errors=[e.to_dict() for e in errors],
            stage_timings_ms=timings,
            status="failed",
        )

    evidences: list[EvidenceItem] = []

    # 2. Form & policy metadata extraction
    t0 = time.perf_counter()
    try:
        form_res = extract_form_and_policy_evidences(claim, policy)
        evidences.extend(form_res.evidences)
        errors.extend(form_res.errors)
    except Exception as exc:
        errors.append(
            PipelineError(
                code=ErrorState.EXTRACTION_FAILED,
                stage="form_extraction",
                message=f"Form extraction crashed: {exc}",
            )
        )
    timings["form_extraction"] = _elapsed_ms(t0)

    # 3. Document extraction (.txt / .pdf)
    t0 = time.perf_counter()
    doc_idx = 0
    for att in claim.attachments:
        if att.status != "ok":
            continue
        if att.detected_modality in ("text", "pdf"):
            try:
                doc_res = extract_document_evidences(att, doc_index=doc_idx)
                evidences.extend(doc_res.evidences)
                errors.extend(doc_res.errors)
                doc_idx += 1
            except Exception as exc:
                errors.append(
                    PipelineError(
                        code=ErrorState.EXTRACTION_FAILED,
                        stage="document_extraction",
                        message=f"Document extraction crashed for '{att.path}': {exc}",
                    )
                )
    timings["document_extraction"] = _elapsed_ms(t0)

    # 4. Image extraction (.svg / raster)
    t0 = time.perf_counter()
    img_idx = 0
    for att in claim.attachments:
        if att.status != "ok":
            continue
        if att.detected_modality == "image":
            try:
                img_res = extract_image_evidences(att, image_index=img_idx)
                evidences.extend(img_res.evidences)
                errors.extend(img_res.errors)
                img_idx += 1
            except Exception as exc:
                errors.append(
                    PipelineError(
                        code=ErrorState.EXTRACTION_FAILED,
                        stage="image_extraction",
                        message=f"Image extraction crashed for '{att.path}': {exc}",
                    )
                )
    timings["image_extraction"] = _elapsed_ms(t0)

    # 5. Policy parsing & facts evaluation
    t0 = time.perf_counter()
    try:
        clauses = parse_policy_clauses(contract_path)
        policy_facts = evaluate_policy_facts(claim, policy)
    except Exception as exc:
        timings["policy_retrieval"] = _elapsed_ms(t0)
        err = PipelineError(
            code=ErrorState.EXTRACTION_FAILED,
            stage="policy_retrieval",
            message=f"Policy loading/evaluation failed: {exc}",
        )
        errors.append(err)
        return PipelineResult(
            claim_id=claim.claim_id,
            errors=[e.to_dict() for e in errors],
            stage_timings_ms=timings,
            status="completed_with_errors",
        )
    timings["policy_retrieval"] = _elapsed_ms(t0)

    # 6. Consistency audit
    t0 = time.perf_counter()
    consistency = audit_consistency(
        evidences,
        policy_facts,
        attachments=claim.attachments,
        config=cfg,
    )
    timings["consistency"] = _elapsed_ms(t0)

    # Retrieve clauses (with consistency flags) for audit completeness
    _retrieved_clauses = retrieve_policy_clauses(
        clauses,
        policy_facts,
        claim.incident_type,
        claim.incident_description,
        missing_mandatory_evidence=consistency.missing_mandatory_evidence,
        has_contradictions=(consistency.status == "inconsistent"),
    )

    # 7. Fraud risk scoring
    t0 = time.perf_counter()
    fraud = score_fraud_risk(evidences, consistency, config=cfg)
    timings["fraud"] = _elapsed_ms(t0)

    # 8. Build & validate EvidenceStore (fail closed)
    t0 = time.perf_counter()
    missing_atts = [att for att in claim.attachments if att.status != "ok"]
    store, store_errors = build_evidence_store(
        claim_id=claim.claim_id,
        evidences=evidences,
        fraud=FraudSummary(score=fraud.score, signals=fraud.signal_messages),
        consistency=ConsistencySummary(
            status=consistency.status,
            issues=consistency.issue_messages,
        ),
        missing_attachments=missing_atts,
    )
    errors.extend(store_errors)
    timings["evidence_store"] = _elapsed_ms(t0)

    if store is None:
        safe_decision = ClaimDecision(
            claim_id=claim.claim_id,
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
            explanation="schema_invalid: EvidenceStore validation failed; halted before arbitration.",
            missing_information=[e.message for e in store_errors],
            limitations=["EvidenceStore failed schema validation."],
        )
        safe_decision.draft_letter = build_draft_letter(safe_decision)
        return PipelineResult(
            claim_id=claim.claim_id,
            evidence_store=None,
            decision=safe_decision,
            errors=[e.to_dict() for e in errors],
            stage_timings_ms=timings,
            status="completed_with_errors",
        )

    if evidence_store_dir is not None:
        save_evidence_store(store, evidence_store_dir / f"{claim.claim_id}.json")

    # 9. Blind arbitration (ONLY validated objects, zero paths/bytes)
    t0 = time.perf_counter()
    decision = arbitrate(store, clauses, policy_facts, consistency, fraud, config=cfg)
    timings["arbitration"] = _elapsed_ms(t0)

    # 10. Post-arbitration citation verification
    t0 = time.perf_counter()
    cit_ok, cit_errors = validate_decision_citations(decision, store, clauses)
    if not cit_ok:
        errors.extend(cit_errors)
        decision = ClaimDecision(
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
            explanation="citation_invalid: Post-arbitration citation validation failed; routed to human_review.",
            missing_information=decision.missing_information,
            limitations=decision.limitations,
        )
    timings["citation_validation"] = _elapsed_ms(t0)

    # 11. Draft letter & export preparation
    t0 = time.perf_counter()
    decision.draft_letter = build_draft_letter(decision)
    timings["export_prep"] = _elapsed_ms(t0)

    status = "completed_with_errors" if errors else "completed"
    return PipelineResult(
        claim_id=claim.claim_id,
        evidence_store=store,
        decision=decision,
        errors=[e.to_dict() for e in errors],
        stage_timings_ms=timings,
        status=status,
    )
