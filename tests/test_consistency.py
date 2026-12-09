"""Tests for cross-modal consistency auditing across DEMO and SYN-001..004."""

from __future__ import annotations

from pathlib import Path

from vericlaim.extractors.document_extractor import extract_document_evidences
from vericlaim.extractors.form_extractor import extract_form_and_policy_evidences
from vericlaim.extractors.image_extractor import extract_image_evidences
from vericlaim.ingestion.loader import load_claim
from vericlaim.policy.retriever import evaluate_policy_facts
from vericlaim.reasoning.consistency import audit_consistency
from vericlaim.schemas import EvidenceItem


def _run_extractors(claim, policy):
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


def test_demo_001_and_syn_001_are_consistent(
    sample_claim_dir: Path,
    synthetic_dataset_dir: Path,
) -> None:
    c_demo, p_demo, _ = load_claim(sample_claim_dir / "claim.json")
    assert c_demo is not None
    ev_demo = _run_extractors(c_demo, p_demo)
    rep_demo = audit_consistency(ev_demo, evaluate_policy_facts(c_demo, p_demo), c_demo.attachments)
    assert rep_demo.status == "consistent"
    assert rep_demo.issues == []

    c1, p1, _ = load_claim(synthetic_dataset_dir / "claims.json", claim_id="CLM-SYN-001")
    assert c1 is not None
    ev1 = _run_extractors(c1, p1)
    rep1 = audit_consistency(ev1, evaluate_policy_facts(c1, p1), c1.attachments)
    assert rep1.status == "consistent"
    assert rep1.issues == []


def test_syn_002_is_ambiguous_with_missing_evidence_never_contradiction(
    synthetic_dataset_dir: Path,
) -> None:
    c2, p2, _ = load_claim(synthetic_dataset_dir / "claims.json", claim_id="CLM-SYN-002")
    assert c2 is not None
    ev2 = _run_extractors(c2, p2)
    rep2 = audit_consistency(ev2, evaluate_policy_facts(c2, p2), c2.attachments)

    assert rep2.status == "ambiguous"
    assert rep2.missing_mandatory_evidence is True
    assert any(i.kind == "missing_evidence" for i in rep2.issues)
    assert not any(i.kind == "material_contradiction" for i in rep2.issues)


def test_syn_003_is_inconsistent_with_amount_and_date_contradictions(
    synthetic_dataset_dir: Path,
) -> None:
    c3, p3, _ = load_claim(synthetic_dataset_dir / "claims.json", claim_id="CLM-SYN-003")
    assert c3 is not None
    ev3 = _run_extractors(c3, p3)
    rep3 = audit_consistency(ev3, evaluate_policy_facts(c3, p3), c3.attachments)

    assert rep3.status == "inconsistent"
    contradiction_fields = {i.field for i in rep3.issues if i.kind == "material_contradiction"}
    assert "amount_eur" in contradiction_fields
    assert "quote_date" in contradiction_fields


def test_syn_004_is_consistent_regarding_facts(synthetic_dataset_dir: Path) -> None:
    c4, p4, _ = load_claim(synthetic_dataset_dir / "claims.json", claim_id="CLM-SYN-004")
    assert c4 is not None
    ev4 = _run_extractors(c4, p4)
    rep4 = audit_consistency(ev4, evaluate_policy_facts(c4, p4), c4.attachments)
    assert rep4.status == "consistent"


def test_amount_tolerance_parameter(synthetic_dataset_dir: Path) -> None:
    c1, p1, _ = load_claim(synthetic_dataset_dir / "claims.json", claim_id="CLM-SYN-001")
    assert c1 is not None
    facts1 = evaluate_policy_facts(c1, p1)
    evidences = [
        EvidenceItem(
            evidence_id="ev-form-estimated-amount",
            source_type="form",
            claim="Form amount 2000 EUR.",
            confidence=1.0,
            attributes={"amount_eur": 2000.0},
        ),
        EvidenceItem(
            evidence_id="ev-pdf-estimate-amount",
            source_type="pdf",
            claim="Estimate amount 1850 EUR.",
            confidence=0.95,
            attributes={"amount_eur": 1850.0},
        ),
    ]
    # 150 / 2000 = 7.5%: consistent under 10% tolerance, inconsistent under 5% tolerance
    rep_ok = audit_consistency(evidences, facts1, amount_tolerance_ratio=0.10)
    assert rep_ok.status == "consistent"
    assert any(i.kind == "expected_variation" for i in rep_ok.issues)

    rep_fail = audit_consistency(evidences, facts1, amount_tolerance_ratio=0.05)
    assert rep_fail.status == "inconsistent"
    assert any(i.kind == "material_contradiction" for i in rep_fail.issues)
