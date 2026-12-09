"""Verification tests comparing pipeline output against expected synthetic references."""

from __future__ import annotations

import json
from pathlib import Path

from vericlaim.evidence.citation_validator import validate_decision_citations
from vericlaim.orchestration.pipeline import run_claim_pipeline
from vericlaim.policy.clause_loader import parse_policy_clauses


def test_four_synthetic_cases_match_expected_results(synthetic_dataset_dir: Path) -> None:
    expected_list = json.loads(
        (synthetic_dataset_dir / "expected-results.json").read_text(encoding="utf-8")
    )
    clauses = parse_policy_clauses(
        synthetic_dataset_dir / "contracts" / "auto-policy-synthetic.md"
    )
    claims_path = synthetic_dataset_dir / "claims.json"

    for expected in expected_list:
        cid = expected["claim_id"]
        res = run_claim_pipeline(claims_path, claim_id=cid)
        assert res.evidence_store is not None, f"{cid}: EvidenceStore is None"
        assert res.decision is not None, f"{cid}: ClaimDecision is None"

        dec = res.decision
        assert dec.decision == expected["coverage_decision"], f"{cid} decision mismatch"
        assert dec.route == expected["route"], f"{cid} route mismatch"
        assert dec.fraud_band == expected["fraud_risk"], f"{cid} fraud_band mismatch"

        for req_clause in expected["required_citations"]:
            assert req_clause in dec.citations.clause_ids, (
                f"{cid} missing required clause {req_clause}"
            )

        ok, cit_errors = validate_decision_citations(dec, res.evidence_store, clauses)
        assert ok is True, f"{cid} invalid citations: {cit_errors}"

        if cid == "CLM-SYN-001":
            assert dec.eligible_amount_eur == 1550.0
        else:
            assert dec.eligible_amount_eur is None


def test_demo_001_evidence_store_comparison_with_expected(sample_claim_dir: Path) -> None:
    expected_store = json.loads(
        (sample_claim_dir / "expected-evidence-store.json").read_text(encoding="utf-8")
    )
    res = run_claim_pipeline(sample_claim_dir / "claim.json")
    assert res.evidence_store is not None
    assert res.decision is not None
    assert res.decision.decision == "covered"
    assert res.decision.eligible_amount_eur == 1550.0

    actual_store = res.evidence_store
    assert actual_store.claim_id == expected_store["claim_id"]
    assert actual_store.domain == expected_store["domain"]
    assert actual_store.consistency.status == expected_store["consistency"]["status"]

    # Core extracted facts align with expected reference
    actual_by_id = {ev.evidence_id: ev for ev in actual_store.evidences}
    assert actual_by_id["ev-form-incident-date"].attributes["incident_date"] == "2026-11-17"
    assert actual_by_id["ev-pdf-estimate-amount"].attributes["amount_eur"] == 1850.0
    assert actual_by_id["ev-image-left-side"].attributes["damaged"] is True
    assert actual_by_id["ev-image-front-bumper"].attributes["damaged"] is False
    assert actual_by_id["ev-image-rear-view"].attributes["damaged"] is False
