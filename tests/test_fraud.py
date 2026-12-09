"""Tests for rule-based heuristic fraud signals and scorer."""

from __future__ import annotations

from pathlib import Path

from vericlaim.extractors.document_extractor import extract_document_evidences
from vericlaim.extractors.form_extractor import extract_form_and_policy_evidences
from vericlaim.extractors.image_extractor import extract_image_evidences
from vericlaim.fraud.scorer import score_fraud_risk
from vericlaim.ingestion.loader import load_claim
from vericlaim.policy.retriever import evaluate_policy_facts
from vericlaim.reasoning.consistency import audit_consistency
from vericlaim.schemas import ConsistencyIssue, ConsistencyReport


def _extract_all(claim, policy):
    evidences = list(extract_form_and_policy_evidences(claim, policy).evidences)
    doc_idx = 0
    img_idx = 0
    for att in claim.attachments:
        if att.detected_modality in ("text", "pdf"):
            evidences.extend(extract_document_evidences(att, doc_index=doc_idx).evidences)
            doc_idx += 1
        elif att.detected_modality == "image":
            evidences.extend(extract_image_evidences(att, image_index=img_idx).evidences)
            img_idx += 1
    return evidences


def test_no_signal_and_determinism_on_syn_001(synthetic_dataset_dir: Path) -> None:
    c1, p1, _ = load_claim(synthetic_dataset_dir / "claims.json", claim_id="CLM-SYN-001")
    assert c1 is not None
    ev1 = _extract_all(c1, p1)
    rep1 = audit_consistency(ev1, evaluate_policy_facts(c1, p1), c1.attachments)

    a1 = score_fraud_risk(ev1, rep1)
    a2 = score_fraud_risk(ev1, rep1)
    assert a1 == a2
    assert a1.score == 0.0
    assert a1.risk_band == "low"
    assert a1.score_type == "heuristic_not_calibrated_probability"
    assert a1.signals == []


def test_one_signal_yields_review_band() -> None:
    rep = ConsistencyReport(
        status="inconsistent",
        issues=[
            ConsistencyIssue(
                issue_id="estimate-predates-incident",
                field="quote_date",
                evidence_ids=["ev-form-incident-date", "ev-pdf-estimate-date"],
                values={},
                comparison_rule="quote_date >= incident_date",
                severity="high",
                kind="material_contradiction",
                handling_recommendation="Fraud review",
                message="Quote predates incident.",
            )
        ],
    )
    assessment = score_fraud_risk([], rep)
    assert len(assessment.signals) == 1
    assert assessment.score == 0.38
    assert assessment.risk_band == "review"
    assert 0.0 <= assessment.score <= 1.0


def test_multi_signal_syn_003_high_risk_and_syn_004_low_risk(
    synthetic_dataset_dir: Path,
) -> None:
    c3, p3, _ = load_claim(synthetic_dataset_dir / "claims.json", claim_id="CLM-SYN-003")
    assert c3 is not None
    ev3 = _extract_all(c3, p3)
    rep3 = audit_consistency(ev3, evaluate_policy_facts(c3, p3), c3.attachments)
    a3 = score_fraud_risk(ev3, rep3)
    assert a3.score >= 0.70
    assert a3.risk_band == "high"
    assert {s.signal_id for s in a3.signals} == {
        "estimate_predates_incident",
        "cross_document_amount_mismatch",
    }

    c4, p4, _ = load_claim(synthetic_dataset_dir / "claims.json", claim_id="CLM-SYN-004")
    assert c4 is not None
    ev4 = _extract_all(c4, p4)
    rep4 = audit_consistency(ev4, evaluate_policy_facts(c4, p4), c4.attachments)
    a4 = score_fraud_risk(ev4, rep4)
    assert a4.score < 0.30
    assert a4.risk_band == "low"


def test_missing_doc_only_adds_zero_fraud_score_and_unknown_band(
    synthetic_dataset_dir: Path,
) -> None:
    c2, p2, _ = load_claim(synthetic_dataset_dir / "claims.json", claim_id="CLM-SYN-002")
    assert c2 is not None
    ev2 = _extract_all(c2, p2)
    rep2 = audit_consistency(ev2, evaluate_policy_facts(c2, p2), c2.attachments)
    a2 = score_fraud_risk(ev2, rep2)
    assert a2.score == 0.0
    assert a2.risk_band == "unknown"
    assert a2.signals == []
