"""Tests for EvidenceStore validation, building, missing-attachment observations, and saving."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from vericlaim.errors import ErrorState
from vericlaim.evidence.store import build_evidence_store, save_evidence_store
from vericlaim.evidence.validator import validate_evidence_store_json
from vericlaim.schemas import (
    AttachmentDescriptor,
    ConsistencySummary,
    EvidenceItem,
    FraudSummary,
)


def _load_expected_store(sample_claim_dir: Path) -> dict:
    return json.loads(
        (sample_claim_dir / "expected-evidence-store.json").read_text(encoding="utf-8")
    )


def test_expected_evidence_store_passes_both_validators(
    sample_claim_dir: Path,
    evidence_store_schema_path: Path,
) -> None:
    raw = _load_expected_store(sample_claim_dir)
    store, errors = validate_evidence_store_json(raw, schema_path=evidence_store_schema_path)
    assert errors == []
    assert store is not None
    assert store.claim_id == "CLM-DEMO-001"
    assert len(store.evidences) == 6


def test_bad_evidence_id_fails_schema_invalid(
    sample_claim_dir: Path,
    evidence_store_schema_path: Path,
) -> None:
    raw = copy.deepcopy(_load_expected_store(sample_claim_dir))
    raw["evidences"][0]["evidence_id"] = "BAD_ID_UPPERCASE"

    store, errors = validate_evidence_store_json(raw, schema_path=evidence_store_schema_path)
    assert store is None
    assert errors
    assert all(e.code == ErrorState.SCHEMA_INVALID for e in errors)


def test_duplicate_evidence_id_fails_schema_invalid(
    sample_claim_dir: Path,
    evidence_store_schema_path: Path,
) -> None:
    raw = copy.deepcopy(_load_expected_store(sample_claim_dir))
    raw["evidences"][1]["evidence_id"] = raw["evidences"][0]["evidence_id"]

    store, errors = validate_evidence_store_json(raw, schema_path=evidence_store_schema_path)
    assert store is None
    assert errors
    assert all(e.code == ErrorState.SCHEMA_INVALID for e in errors)
    assert any("Duplicate evidence_id" in e.message for e in errors)


def test_confidence_out_of_range_fails_schema_invalid(
    sample_claim_dir: Path,
    evidence_store_schema_path: Path,
) -> None:
    raw = copy.deepcopy(_load_expected_store(sample_claim_dir))
    raw["evidences"][0]["confidence"] = 1.5

    store, errors = validate_evidence_store_json(raw, schema_path=evidence_store_schema_path)
    assert store is None
    assert errors
    assert all(e.code == ErrorState.SCHEMA_INVALID for e in errors)


def test_bad_source_type_fails_schema_invalid(
    sample_claim_dir: Path,
    evidence_store_schema_path: Path,
) -> None:
    raw = copy.deepcopy(_load_expected_store(sample_claim_dir))
    raw["evidences"][0]["source_type"] = "video"

    store, errors = validate_evidence_store_json(raw, schema_path=evidence_store_schema_path)
    assert store is None
    assert errors
    assert all(e.code == ErrorState.SCHEMA_INVALID for e in errors)


def test_missing_required_field_fails_schema_invalid(
    sample_claim_dir: Path,
    evidence_store_schema_path: Path,
) -> None:
    raw = copy.deepcopy(_load_expected_store(sample_claim_dir))
    del raw["consistency"]

    store, errors = validate_evidence_store_json(raw, schema_path=evidence_store_schema_path)
    assert store is None
    assert errors
    assert all(e.code == ErrorState.SCHEMA_INVALID for e in errors)


def test_build_evidence_store_records_missing_attachment_and_saves(
    tmp_path: Path,
    evidence_store_schema_path: Path,
) -> None:
    ev = EvidenceItem(
        evidence_id="ev-form-incident-date",
        source_type="form",
        claim="Incident date is 2026-11-20.",
        confidence=1.0,
    )
    missing = AttachmentDescriptor(
        path="missing-estimate.txt",
        status="missing_attachment",
    )

    store, errors = build_evidence_store(
        claim_id="CLM-SYN-002",
        evidences=[ev],
        fraud=FraudSummary(score=0.0, signals=[]),
        consistency=ConsistencySummary(status="ambiguous", issues=["Missing estimate."]),
        missing_attachments=[missing],
        schema_path=evidence_store_schema_path,
    )
    assert errors == []
    assert store is not None
    assert len(store.evidences) == 2
    missing_ev = store.evidences[1]
    assert missing_ev.source_type == "form"
    assert missing_ev.attributes["missing"] is True

    out_path = tmp_path / "audit" / "store.json"
    save_evidence_store(store, out_path)
    assert out_path.is_file()
    loaded = json.loads(out_path.read_text(encoding="utf-8"))
    assert loaded["claim_id"] == "CLM-SYN-002"


def test_build_evidence_store_fails_closed_on_duplicate_id(
    evidence_store_schema_path: Path,
) -> None:
    ev1 = EvidenceItem(
        evidence_id="ev-form-a",
        source_type="form",
        claim="First",
        confidence=1.0,
    )
    ev2 = EvidenceItem(
        evidence_id="ev-form-a",
        source_type="form",
        claim="Duplicate",
        confidence=0.8,
    )
    store, errors = build_evidence_store(
        claim_id="CLM-DUP",
        evidences=[ev1, ev2],
        fraud=FraudSummary(score=0.0, signals=[]),
        consistency=ConsistencySummary(status="consistent", issues=[]),
        schema_path=evidence_store_schema_path,
    )
    assert store is None
    assert any(e.code == ErrorState.SCHEMA_INVALID for e in errors)
