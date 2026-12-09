"""Tests for blind arbitrator, deterministic decision rules, and isolation guarantees."""

from __future__ import annotations

import builtins
import inspect
import os
from pathlib import Path

from vericlaim.decision.arbitrator import arbitrate
from vericlaim.evidence.store import build_evidence_store
from vericlaim.extractors.document_extractor import extract_document_evidences
from vericlaim.extractors.form_extractor import extract_form_and_policy_evidences
from vericlaim.extractors.image_extractor import extract_image_evidences
from vericlaim.fraud.scorer import score_fraud_risk
from vericlaim.ingestion.loader import load_claim
from vericlaim.policy.clause_loader import parse_policy_clauses
from vericlaim.policy.retriever import evaluate_policy_facts
from vericlaim.reasoning.consistency import audit_consistency


def _prepare_arbitration_inputs(claims_path: Path, claim_id: str | None, contract_path: Path):
    claim, policy, _ = load_claim(claims_path, claim_id=claim_id)
    assert claim is not None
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

    facts = evaluate_policy_facts(claim, policy)
    consistency = audit_consistency(evidences, facts, claim.attachments)
    fraud = score_fraud_risk(evidences, consistency)
    clauses = parse_policy_clauses(contract_path)

    store, errors = build_evidence_store(
        claim_id=claim.claim_id,
        evidences=evidences,
        fraud={"score": fraud.score, "signals": fraud.signal_messages},
        consistency={"status": consistency.status, "issues": consistency.issue_messages},
    )
    assert errors == []
    assert store is not None
    return store, clauses, facts, consistency, fraud


def test_arbitrate_signature_has_no_path_or_bytes_parameters() -> None:
    sig = inspect.signature(arbitrate)
    for param_name, param in sig.parameters.items():
        ann = str(param.annotation)
        assert "Path" not in ann, f"Parameter {param_name} must not accept Path"
        assert "bytes" not in ann, f"Parameter {param_name} must not accept bytes"
        assert "dir" not in param_name.lower()


def test_rule5_covered_syn_001_and_deductible_math(synthetic_dataset_dir: Path) -> None:
    contract_path = synthetic_dataset_dir / "contracts" / "auto-policy-synthetic.md"
    store, clauses, facts, consistency, fraud = _prepare_arbitration_inputs(
        synthetic_dataset_dir / "claims.json", "CLM-SYN-001", contract_path
    )
    dec = arbitrate(store, clauses, facts, consistency, fraud)
    assert dec.decision == "covered"
    assert dec.route == "automatic"
    assert dec.needs_human_review is False
    assert dec.eligible_amount_eur == 1550.0
    assert set(dec.citations.clause_ids) == {"C-01", "C-05"}


def test_rule2_missing_evidence_syn_002_human_review(synthetic_dataset_dir: Path) -> None:
    contract_path = synthetic_dataset_dir / "contracts" / "auto-policy-synthetic.md"
    store, clauses, facts, consistency, fraud = _prepare_arbitration_inputs(
        synthetic_dataset_dir / "claims.json", "CLM-SYN-002", contract_path
    )
    dec = arbitrate(store, clauses, facts, consistency, fraud)
    assert dec.decision == "undetermined"
    assert dec.route == "human_review"
    assert dec.needs_human_review is True
    assert dec.eligible_amount_eur is None
    assert dec.citations.clause_ids == ["C-03"]


def test_rule3_high_fraud_syn_003_routes_fraud_review_never_not_covered(
    synthetic_dataset_dir: Path,
) -> None:
    contract_path = synthetic_dataset_dir / "contracts" / "auto-policy-synthetic.md"
    store, clauses, facts, consistency, fraud = _prepare_arbitration_inputs(
        synthetic_dataset_dir / "claims.json", "CLM-SYN-003", contract_path
    )
    dec = arbitrate(store, clauses, facts, consistency, fraud)
    assert dec.decision == "undetermined"
    assert dec.decision != "not_covered"
    assert dec.route == "fraud_review"
    assert dec.needs_human_review is True
    assert dec.eligible_amount_eur is None
    assert set(dec.citations.clause_ids) == {"C-01", "C-04"}


def test_rule4_excluded_cause_syn_004_not_covered(synthetic_dataset_dir: Path) -> None:
    contract_path = synthetic_dataset_dir / "contracts" / "auto-policy-synthetic.md"
    store, clauses, facts, consistency, fraud = _prepare_arbitration_inputs(
        synthetic_dataset_dir / "claims.json", "CLM-SYN-004", contract_path
    )
    dec = arbitrate(store, clauses, facts, consistency, fraud)
    assert dec.decision == "not_covered"
    assert dec.route == "automatic"
    assert dec.needs_human_review is False
    assert dec.eligible_amount_eur is None
    assert dec.citations.clause_ids == ["C-02"]


def test_blind_arbitrator_succeeds_with_zero_filesystem_access(
    synthetic_dataset_dir: Path,
    monkeypatch,
) -> None:
    contract_path = synthetic_dataset_dir / "contracts" / "auto-policy-synthetic.md"
    store, clauses, facts, consistency, fraud = _prepare_arbitration_inputs(
        synthetic_dataset_dir / "claims.json", "CLM-SYN-001", contract_path
    )
    expected = arbitrate(store, clauses, facts, consistency, fraud)

    def _forbidden(*args, **kwargs):
        raise PermissionError("Filesystem access is forbidden inside blind arbitrator")

    monkeypatch.setattr(builtins, "open", _forbidden)
    monkeypatch.setattr(Path, "read_text", _forbidden)
    monkeypatch.setattr(Path, "read_bytes", _forbidden)
    monkeypatch.setattr(os.path, "exists", _forbidden)

    actual = arbitrate(store, clauses, facts, consistency, fraud)
    assert actual == expected


def test_fabricated_or_missing_clause_citation_falls_back_to_human_review(
    synthetic_dataset_dir: Path,
) -> None:
    contract_path = synthetic_dataset_dir / "contracts" / "auto-policy-synthetic.md"
    store, _clauses, facts, consistency, fraud = _prepare_arbitration_inputs(
        synthetic_dataset_dir / "claims.json", "CLM-SYN-001", contract_path
    )
    # Pass empty clauses so C-01/C-05 cannot be verified -> must trigger citation_invalid fallback
    dec = arbitrate(store, [], facts, consistency, fraud)
    assert dec.decision == "undetermined"
    assert dec.route == "human_review"
    assert dec.needs_human_review is True
    assert "citation_invalid" in dec.explanation
    assert dec.citations.evidence_ids == []
    assert dec.citations.clause_ids == []
