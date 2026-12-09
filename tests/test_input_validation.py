"""Tests for dual-format claim ingestion, validation, and modality classification."""

from __future__ import annotations

import json
from pathlib import Path

from vericlaim.errors import ErrorState
from vericlaim.ingestion.loader import list_claims, load_claim


def test_load_sample_claim_demo_001(sample_claim_dir: Path) -> None:
    claim, policy, errors = load_claim(sample_claim_dir / "claim.json")
    assert errors == []
    assert claim is not None
    assert policy is not None
    assert claim.claim_id == "CLM-DEMO-001"
    assert claim.source_format == "sample_claim"
    assert claim.estimated_amount_eur == 1850.0
    assert policy.policy_id == "POL-SYN-001"
    assert policy.deductible_eur == 300.0
    assert len(claim.attachments) == 4

    estimate_att = next(a for a in claim.attachments if a.path == "repair-estimate.txt")
    assert estimate_att.status == "ok"
    assert estimate_att.declared_type == "pdf"
    assert estimate_att.detected_modality == "text"
    assert any("differs from detected modality" in w for w in estimate_att.warnings)


def test_list_and_load_synthetic_claims(synthetic_dataset_dir: Path) -> None:
    claims_path = synthetic_dataset_dir / "claims.json"
    ids = list_claims(claims_path)
    assert ids == ["CLM-SYN-001", "CLM-SYN-002", "CLM-SYN-003", "CLM-SYN-004"]

    for cid in ids:
        claim, policy, errors = load_claim(claims_path, claim_id=cid)
        assert errors == [], f"Unexpected errors for {cid}: {errors}"
        assert claim is not None
        assert policy is not None
        assert claim.claim_id == cid
        assert claim.source_format == "synthetic_dataset"
        assert all(a.status == "ok" for a in claim.attachments)


def test_invalid_json_fails_safely(tmp_path: Path) -> None:
    bad_file = tmp_path / "claim.json"
    bad_file.write_text("{not valid json", encoding="utf-8")

    claim, policy, errors = load_claim(bad_file)
    assert claim is None
    assert policy is None
    assert any(e.code == ErrorState.INVALID_INPUT for e in errors)


def test_unknown_policy_fails_with_invalid_input(tmp_path: Path) -> None:
    (tmp_path / "policies.json").write_text("[]", encoding="utf-8")
    (tmp_path / "claims.json").write_text(
        json.dumps(
            [
                {
                    "claim_id": "CLM-X",
                    "policy_id": "POL-UNKNOWN",
                    "incident": {"date": "2026-11-17", "description": "Test"},
                    "estimated_amount_eur": 500,
                    "attachments": [],
                }
            ]
        ),
        encoding="utf-8",
    )

    claim, policy, errors = load_claim(tmp_path / "claims.json", claim_id="CLM-X")
    assert claim is None
    assert policy is None
    assert any(e.code == ErrorState.INVALID_INPUT and "Unknown policy_id" in e.message for e in errors)


def test_negative_and_non_numeric_amount_fail(tmp_path: Path) -> None:
    for bad_amt in (-100, "abc"):
        (tmp_path / "claim.json").write_text(
            json.dumps(
                {
                    "claim_id": "CLM-BAD-AMT",
                    "incident": {"date": "2026-11-17", "estimated_amount_eur": bad_amt},
                    "policy": {"policy_id": "POL-1", "deductible_eur": 100},
                    "attachments": [],
                }
            ),
            encoding="utf-8",
        )
        claim, _, errors = load_claim(tmp_path / "claim.json")
        assert claim is None
        assert any(e.code == ErrorState.INVALID_INPUT for e in errors)


def test_bad_date_fails_with_invalid_input(tmp_path: Path) -> None:
    (tmp_path / "claim.json").write_text(
        json.dumps(
            {
                "claim_id": "CLM-BAD-DATE",
                "incident": {"date": "17-11-2026", "estimated_amount_eur": 100},
                "policy": {"policy_id": "POL-1", "deductible_eur": 100},
                "attachments": [],
            }
        ),
        encoding="utf-8",
    )
    claim, _, errors = load_claim(tmp_path / "claim.json")
    assert claim is None
    assert any(e.code == ErrorState.INVALID_INPUT and "Invalid ISO incident date" in e.message for e in errors)


def test_missing_and_empty_attachments_are_recorded_not_dropped(tmp_path: Path) -> None:
    empty_file = tmp_path / "empty.txt"
    empty_file.write_text("", encoding="utf-8")

    (tmp_path / "claim.json").write_text(
        json.dumps(
            {
                "claim_id": "CLM-ATT",
                "incident": {"date": "2026-11-17", "estimated_amount_eur": 500},
                "policy": {"policy_id": "POL-1", "deductible_eur": 100},
                "attachments": [
                    {"type": "pdf", "path": "missing.txt"},
                    {"type": "pdf", "path": "empty.txt"},
                ],
            }
        ),
        encoding="utf-8",
    )

    claim, _, errors = load_claim(tmp_path / "claim.json")
    assert claim is not None
    assert len(claim.attachments) == 2
    assert claim.attachments[0].status == "missing_attachment"
    assert claim.attachments[1].status == "empty"
    assert any(e.code == ErrorState.MISSING_ATTACHMENT for e in errors)
    assert any(e.code == ErrorState.LOW_QUALITY for e in errors)


def test_path_traversal_and_duplicate_files(tmp_path: Path) -> None:
    sub = tmp_path / "sub"
    sub.mkdir()
    (tmp_path / "secret.txt").write_text("outside", encoding="utf-8")
    (sub / "a.txt").write_text("same content", encoding="utf-8")
    (sub / "b.txt").write_text("same content", encoding="utf-8")

    (sub / "claim.json").write_text(
        json.dumps(
            {
                "claim_id": "CLM-SEC",
                "incident": {"date": "2026-11-17", "estimated_amount_eur": 500},
                "policy": {"policy_id": "POL-1", "deductible_eur": 100},
                "attachments": [
                    {"type": "pdf", "path": "../../secret.txt"},
                    {"type": "pdf", "path": "a.txt"},
                    {"type": "pdf", "path": "b.txt"},
                ],
            }
        ),
        encoding="utf-8",
    )

    claim, _, errors = load_claim(sub / "claim.json")
    assert claim is not None
    assert claim.attachments[0].status == "path_escape"
    assert claim.attachments[1].is_duplicate is False
    assert claim.attachments[2].is_duplicate is True
    assert any(e.code == ErrorState.INVALID_INPUT and "traversal" in e.message.lower() for e in errors)
    assert any(e.code == ErrorState.INVALID_INPUT and "Duplicate" in e.message for e in errors)
