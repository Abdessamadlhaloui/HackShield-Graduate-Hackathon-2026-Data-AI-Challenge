"""Perturbation tests using tmp_path copies (never mutating data/)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from vericlaim.errors import ErrorState
from vericlaim.orchestration.pipeline import run_claim_pipeline


def _copy_syn_claim_to_tmp(
    synthetic_dataset_dir: Path,
    sample_claim_dir: Path,
    tmp_path: Path,
    claim_id: str,
) -> tuple[Path, Path]:
    """Copy synthetic dataset + sample attachments into an isolated tmp_path."""
    syn_dst = tmp_path / "synthetic-dataset"
    smp_dst = tmp_path / "sample-claim"
    shutil.copytree(synthetic_dataset_dir, syn_dst)
    shutil.copytree(sample_claim_dir, smp_dst)
    return syn_dst / "claims.json", syn_dst / "policies.json"


def _mutate_claim(claims_file: Path, claim_id: str, mutator) -> None:
    items = json.loads(claims_file.read_text(encoding="utf-8"))
    for item in items:
        if item["claim_id"] == claim_id:
            mutator(item)
            break
    claims_file.write_text(json.dumps(items, indent=2), encoding="utf-8")


def test_perturbation_missing_attachment_routes_human_review(
    synthetic_dataset_dir: Path,
    sample_claim_dir: Path,
    tmp_path: Path,
) -> None:
    claims_file, policies_file = _copy_syn_claim_to_tmp(
        synthetic_dataset_dir, sample_claim_dir, tmp_path, "CLM-SYN-001"
    )
    _mutate_claim(
        claims_file,
        "CLM-SYN-001",
        lambda c: c["attachments"].append("does-not-exist.txt"),
    )
    res = run_claim_pipeline(claims_file, claim_id="CLM-SYN-001", policies_path=policies_file)
    assert res.decision is not None
    assert res.decision.decision == "undetermined"
    assert res.decision.route == "human_review"
    assert any(e["code"] == ErrorState.MISSING_ATTACHMENT.value for e in res.errors)


def test_perturbation_corrupt_pdf_and_corrupt_image(
    synthetic_dataset_dir: Path,
    sample_claim_dir: Path,
    tmp_path: Path,
) -> None:
    claims_file, policies_file = _copy_syn_claim_to_tmp(
        synthetic_dataset_dir, sample_claim_dir, tmp_path, "CLM-SYN-001"
    )
    (tmp_path / "synthetic-dataset" / "bad.pdf").write_bytes(b"%PDF-1.4\nbroken")
    (tmp_path / "synthetic-dataset" / "bad.png").write_bytes(b"not-a-png")

    _mutate_claim(
        claims_file,
        "CLM-SYN-001",
        lambda c: c.update({"attachments": ["bad.pdf", "bad.png"]}),
    )
    res = run_claim_pipeline(claims_file, claim_id="CLM-SYN-001", policies_path=policies_file)
    assert res.decision is not None
    assert res.decision.decision == "undetermined"
    assert res.decision.route == "human_review"
    assert any(e["code"] == ErrorState.EXTRACTION_FAILED.value for e in res.errors)


def test_perturbation_empty_and_unsupported_files(
    synthetic_dataset_dir: Path,
    sample_claim_dir: Path,
    tmp_path: Path,
) -> None:
    claims_file, policies_file = _copy_syn_claim_to_tmp(
        synthetic_dataset_dir, sample_claim_dir, tmp_path, "CLM-SYN-001"
    )
    (tmp_path / "synthetic-dataset" / "empty.txt").write_text("", encoding="utf-8")
    (tmp_path / "synthetic-dataset" / "payload.exe").write_bytes(b"MZ")

    _mutate_claim(
        claims_file,
        "CLM-SYN-001",
        lambda c: c.update({"attachments": ["empty.txt", "payload.exe"]}),
    )
    res = run_claim_pipeline(claims_file, claim_id="CLM-SYN-001", policies_path=policies_file)
    assert res.decision is not None
    assert res.decision.decision == "undetermined"
    assert res.decision.route == "human_review"
    codes = {e["code"] for e in res.errors}
    assert ErrorState.LOW_QUALITY.value in codes
    assert ErrorState.UNSUPPORTED_TYPE.value in codes


def test_perturbation_unknown_policy_fails_safely(
    synthetic_dataset_dir: Path,
    sample_claim_dir: Path,
    tmp_path: Path,
) -> None:
    claims_file, policies_file = _copy_syn_claim_to_tmp(
        synthetic_dataset_dir, sample_claim_dir, tmp_path, "CLM-SYN-001"
    )
    _mutate_claim(claims_file, "CLM-SYN-001", lambda c: c.update({"policy_id": "POL-NOPE"}))
    res = run_claim_pipeline(claims_file, claim_id="CLM-SYN-001", policies_path=policies_file)
    assert res.status == "failed"
    assert res.decision is None
    assert any(e["code"] == ErrorState.INVALID_INPUT.value for e in res.errors)


def test_perturbation_altered_incident_date_outside_policy_dates(
    synthetic_dataset_dir: Path,
    sample_claim_dir: Path,
    tmp_path: Path,
) -> None:
    claims_file, policies_file = _copy_syn_claim_to_tmp(
        synthetic_dataset_dir, sample_claim_dir, tmp_path, "CLM-SYN-001"
    )
    # Before effective_from (2026-01-01)
    _mutate_claim(
        claims_file,
        "CLM-SYN-001",
        lambda c: c["incident"].update({"date": "2025-12-15"}),
    )
    res_before = run_claim_pipeline(claims_file, claim_id="CLM-SYN-001", policies_path=policies_file)
    assert res_before.decision is not None
    assert res_before.decision.decision != "covered"

    # After effective_to (2026-12-31)
    _mutate_claim(
        claims_file,
        "CLM-SYN-001",
        lambda c: c["incident"].update({"date": "2027-02-01"}),
    )
    res_after = run_claim_pipeline(claims_file, claim_id="CLM-SYN-001", policies_path=policies_file)
    assert res_after.decision is not None
    assert res_after.decision.decision != "covered"


def test_perturbation_altered_amount_triggers_review(
    synthetic_dataset_dir: Path,
    sample_claim_dir: Path,
    tmp_path: Path,
) -> None:
    claims_file, policies_file = _copy_syn_claim_to_tmp(
        synthetic_dataset_dir, sample_claim_dir, tmp_path, "CLM-SYN-001"
    )
    _mutate_claim(claims_file, "CLM-SYN-001", lambda c: c.update({"estimated_amount_eur": 8500}))
    res = run_claim_pipeline(claims_file, claim_id="CLM-SYN-001", policies_path=policies_file)
    assert res.decision is not None
    assert res.decision.decision == "undetermined"
    assert res.decision.route in ("human_review", "fraud_review")


def test_perturbation_remove_estimate_from_syn_001_routes_human_review(
    synthetic_dataset_dir: Path,
    sample_claim_dir: Path,
    tmp_path: Path,
) -> None:
    claims_file, policies_file = _copy_syn_claim_to_tmp(
        synthetic_dataset_dir, sample_claim_dir, tmp_path, "CLM-SYN-001"
    )
    _mutate_claim(
        claims_file,
        "CLM-SYN-001",
        lambda c: c.update({"attachments": ["../sample-claim/damage-left-side.svg"]}),
    )
    res = run_claim_pipeline(claims_file, claim_id="CLM-SYN-001", policies_path=policies_file)
    assert res.decision is not None
    assert res.decision.decision == "undetermined"
    assert res.decision.route == "human_review"
    assert res.decision.fraud_band == "unknown"
    assert "C-03" in res.decision.citations.clause_ids


def test_perturbation_duplicate_attachment_by_sha256(
    synthetic_dataset_dir: Path,
    sample_claim_dir: Path,
    tmp_path: Path,
) -> None:
    claims_file, policies_file = _copy_syn_claim_to_tmp(
        synthetic_dataset_dir, sample_claim_dir, tmp_path, "CLM-SYN-001"
    )
    orig = tmp_path / "sample-claim" / "repair-estimate.txt"
    dup = tmp_path / "synthetic-dataset" / "repair-estimate-copy.txt"
    dup.write_bytes(orig.read_bytes())

    _mutate_claim(
        claims_file,
        "CLM-SYN-001",
        lambda c: c["attachments"].append("repair-estimate-copy.txt"),
    )
    res = run_claim_pipeline(claims_file, claim_id="CLM-SYN-001", policies_path=policies_file)
    assert res.decision is not None
    assert any("Duplicate" in e["message"] for e in res.errors)
