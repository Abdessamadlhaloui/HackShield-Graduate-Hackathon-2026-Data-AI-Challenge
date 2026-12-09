"""Tests for strict citation validation (evidence IDs and policy clause IDs)."""

from __future__ import annotations

from pathlib import Path

from vericlaim.errors import ErrorState
from vericlaim.evidence.citation_validator import (
    validate_citations,
    validate_decision_citations,
)
from vericlaim.evidence.store import build_evidence_store
from vericlaim.policy.clause_loader import parse_policy_clauses
from vericlaim.schemas import (
    ClaimDecision,
    ConsistencySummary,
    EvidenceItem,
    FraudSummary,
)


def _sample_store_and_clauses(synthetic_dataset_dir: Path):
    clauses = parse_policy_clauses(synthetic_dataset_dir / "contracts" / "auto-policy-synthetic.md")
    store, errors = build_evidence_store(
        claim_id="CLM-SYN-001",
        evidences=[
            EvidenceItem(
                evidence_id="ev-form-incident-date",
                source_type="form",
                claim="Date is 2026-11-17.",
                confidence=1.0,
            ),
            EvidenceItem(
                evidence_id="ev-pdf-estimate-amount",
                source_type="pdf",
                claim="Estimate is 1850 EUR.",
                confidence=0.95,
            ),
        ],
        fraud=FraudSummary(score=0.1, signals=[]),
        consistency=ConsistencySummary(status="consistent", issues=[]),
    )
    assert errors == []
    assert store is not None
    return store, clauses


def test_valid_citations_pass(synthetic_dataset_dir: Path) -> None:
    store, clauses = _sample_store_and_clauses(synthetic_dataset_dir)
    ok, errors = validate_citations(
        ["ev-form-incident-date", "ev-pdf-estimate-amount"],
        ["C-01", "C-05"],
        store,
        clauses,
    )
    assert ok is True
    assert errors == []


def test_invented_evidence_id_rejected(synthetic_dataset_dir: Path) -> None:
    store, clauses = _sample_store_and_clauses(synthetic_dataset_dir)
    ok, errors = validate_citations(
        ["ev-form-incident-date", "ev-invented-999"],
        ["C-01"],
        store,
        clauses,
    )
    assert ok is False
    assert len(errors) == 1
    assert errors[0].code == ErrorState.CITATION_INVALID
    assert "ev-invented-999" in errors[0].message


def test_malformed_and_duplicate_citations_rejected(synthetic_dataset_dir: Path) -> None:
    store, clauses = _sample_store_and_clauses(synthetic_dataset_dir)
    ok, errors = validate_citations(
        ["BAD_ID", "ev-form-incident-date", "ev-form-incident-date"],
        ["C-01", "C-01", "C-99"],
        store,
        clauses,
    )
    assert ok is False
    assert len(errors) == 4
    assert all(e.code == ErrorState.CITATION_INVALID for e in errors)


def test_invented_evidence_id_cannot_reach_final_decision_output(
    synthetic_dataset_dir: Path,
) -> None:
    store, clauses = _sample_store_and_clauses(synthetic_dataset_dir)
    bad_decision = ClaimDecision(
        claim_id="CLM-SYN-001",
        decision="covered",
        route="automatic",
        needs_human_review=False,
        fraud_score=0.1,
        fraud_signals=[],
        eligible_amount_eur=1550.0,
        citations=["ev-form-incident-date", "ev-fabricated-evidence", "C-01"],
        confidence=0.9,
        explanation="Covered.",
    )
    ok, errors = validate_decision_citations(bad_decision, store, clauses)
    assert ok is False
    assert any(
        e.code == ErrorState.CITATION_INVALID and "ev-fabricated-evidence" in e.message
        for e in errors
    )
