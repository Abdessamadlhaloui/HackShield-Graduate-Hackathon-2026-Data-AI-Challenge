"""Tests for Pydantic v2 schemas and error contracts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from vericlaim.errors import ErrorState, PipelineError
from vericlaim.schemas import (
    ClaimDecision,
    EvidenceStore,
    NormalizedClaim,
    PipelineResult,
)


def test_pipeline_error_serialization() -> None:
    err = PipelineError(
        code=ErrorState.INVALID_INPUT,
        stage="ingestion",
        message="Missing claim_id",
        details={"field": "claim_id"},
    )
    assert err.to_dict() == {
        "code": "invalid_input",
        "stage": "ingestion",
        "message": "Missing claim_id",
        "details": {"field": "claim_id"},
    }


def test_expected_evidence_store_loads_into_pydantic(sample_claim_dir: Path) -> None:
    raw = json.loads((sample_claim_dir / "expected-evidence-store.json").read_text(encoding="utf-8"))
    store = EvidenceStore.model_validate(raw)
    assert store.claim_id == "CLM-DEMO-001"
    assert store.domain == "auto"
    assert len(store.evidences) == 6
    assert store.consistency.status == "consistent"


def test_evidence_store_rejects_duplicate_ids() -> None:
    payload = {
        "claim_id": "CLM-TEST-1",
        "domain": "auto",
        "evidences": [
            {
                "evidence_id": "ev-form-date",
                "source_type": "form",
                "claim": "Date is 2026-11-17",
                "confidence": 1.0,
            },
            {
                "evidence_id": "ev-form-date",
                "source_type": "form",
                "claim": "Duplicate ID",
                "confidence": 0.9,
            },
        ],
        "fraud": {"score": 0.1, "signals": []},
        "consistency": {"status": "consistent", "issues": []},
    }
    with pytest.raises(ValidationError, match="Duplicate evidence_id"):
        EvidenceStore.model_validate(payload)


def test_claim_decision_and_pipeline_result_models() -> None:
    claim = NormalizedClaim(claim_id="CLM-1")
    decision = ClaimDecision(
        claim_id=claim.claim_id,
        decision="covered",
        route="automatic",
        needs_human_review=False,
        fraud_score=0.1,
        fraud_signals=[],
        eligible_amount_eur=1550.0,
        citations=["ev-form-date", "C-01", "C-05"],
        confidence=0.92,
        explanation="Covered collision.",
    )
    result = PipelineResult(claim_id="CLM-1", decision=decision, status="completed")
    assert result.decision is not None
    assert result.decision.eligible_amount_eur == 1550.0
