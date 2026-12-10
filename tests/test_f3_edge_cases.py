"""Task F3 edge-case, mixed-batch, policy-variant, and output-schema tests."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from jsonschema import Draft202012Validator

from vericlaim.cli import main as cli_main
from vericlaim.orchestration.pipeline import run_claim_pipeline
from vericlaim.policy.clause_loader import normalize_coverage_name, parse_policy_clauses


def test_policy_contract_heading_variants_and_whitespace(
    synthetic_dataset_dir: Path,
    tmp_path: Path,
) -> None:
    orig = (
        synthetic_dataset_dir / "contracts" / "auto-policy-synthetic.md"
    ).read_text(encoding="utf-8")

    # Variant 1: ### C-01 - Heading with trailing spaces
    v1 = orig.replace("## Clause C-", "### C-")
    v1 = "\n".join(line + "   " for line in v1.splitlines())
    p1 = tmp_path / "policy_v1.md"
    p1.write_text(v1, encoding="utf-8")
    c1 = parse_policy_clauses(p1)
    assert [c.clause_id for c in c1] == ["C-01", "C-02", "C-03", "C-04", "C-05"]

    # Variant 2: Clause C-01: Heading (no ##)
    v2 = orig.replace("## Clause ", "Clause ").replace(" - ", ": ")
    p2 = tmp_path / "policy_v2.md"
    p2.write_text(v2, encoding="utf-8")
    c2 = parse_policy_clauses(p2)
    assert [c.clause_id for c in c2] == ["C-01", "C-02", "C-03", "C-04", "C-05"]

    # Variant 3: Bare C-01 - Heading
    v3 = orig.replace("## Clause ", "")
    p3 = tmp_path / "policy_v3.md"
    p3.write_text(v3, encoding="utf-8")
    c3 = parse_policy_clauses(p3)
    assert [c.clause_id for c in c3] == ["C-01", "C-02", "C-03", "C-04", "C-05"]


def test_coverage_french_english_accents_and_unknown_coverage_routes_human_review(
    sample_claim_dir: Path,
    tmp_path: Path,
) -> None:
    # Mixed case & accents normalize cleanly
    assert normalize_coverage_name("  Dommages Collision  ") == "collision_damage"
    assert normalize_coverage_name("Responsabilité Civile") == "third_party_liability"
    assert normalize_coverage_name("Bris de Glace") == "glass"

    # Unknown coverage term must route to human_review, NOT covered or automatic not_covered
    shutil.copytree(sample_claim_dir, tmp_path / "claim_unk")
    claim_path = tmp_path / "claim_unk" / "claim.json"
    obj = json.loads(claim_path.read_text(encoding="utf-8"))
    obj["policy"]["coverage"] = ["Garantie Spéciale Inconnue"]
    claim_path.write_text(json.dumps(obj, indent=2), encoding="utf-8")

    res = run_claim_pipeline(claim_path)
    assert res.decision is not None
    assert res.decision.decision == "undetermined"
    assert res.decision.route == "human_review"


def test_mixed_batch_run_all_never_aborts_and_returns_expected_exit_code(
    sample_claim_dir: Path,
    tmp_path: Path,
) -> None:
    ds = tmp_path / "mixed"
    ds.mkdir()
    shutil.copy(sample_claim_dir / "damage-left-side.svg", ds / "damage-left-side.svg")
    shutil.copy(sample_claim_dir / "repair-estimate.txt", ds / "repair-estimate.txt")
    (ds / "corrupt.pdf").write_bytes(b"%PDF-1.4\nbad-stream")

    policies = [
        {
            "policy_id": "POL-MIX-1",
            "product": "auto-premium",
            "effective_from": "2026-01-01",
            "effective_to": "2026-12-31",
            "coverage": ["collision_damage"],
            "deductible_eur": 300,
        }
    ]
    (ds / "policies.json").write_text(json.dumps(policies), encoding="utf-8")

    claims = [
        {
            "claim_id": "MIX-GOOD",
            "policy_id": "POL-MIX-1",
            "incident": {"date": "2026-11-17", "type": "collision", "description": "Left door."},
            "estimated_amount_eur": 1850,
            "attachments": ["damage-left-side.svg", "repair-estimate.txt"],
        },
        {
            "claim_id": "MIX-MISSING",
            "policy_id": "POL-MIX-1",
            "incident": {"date": "2026-11-17", "type": "collision", "description": "Left door."},
            "estimated_amount_eur": 1850,
            "attachments": ["damage-left-side.svg", "missing-file.txt"],
        },
        {
            "claim_id": "MIX-CORRUPT-PDF",
            "policy_id": "POL-MIX-1",
            "incident": {"date": "2026-11-17", "type": "collision", "description": "Left door."},
            "estimated_amount_eur": 1850,
            "attachments": ["damage-left-side.svg", "corrupt.pdf"],
        },
        {
            "claim_id": "MIX-BAD-DATE",
            "policy_id": "POL-MIX-1",
            "incident": {"date": "not-a-date", "type": "collision", "description": "Bad."},
            "estimated_amount_eur": 1850,
            "attachments": [],
        },
    ]
    (ds / "claims.json").write_text(json.dumps(claims), encoding="utf-8")

    out_file = tmp_path / "batch_out.json"
    ev_dir = tmp_path / "ev_stores"
    rc = cli_main(
        [
            "run-all",
            "--dataset",
            str(ds),
            "--output",
            str(out_file),
            "--evidence-dir",
            str(ev_dir),
        ]
    )
    # MIX-BAD-DATE fails ingestion -> documented exit code 2, while all 4 claims are reported
    assert rc == 2
    batch = json.loads(out_file.read_text(encoding="utf-8"))
    assert [item["claim_id"] for item in batch] == [
        "MIX-GOOD",
        "MIX-MISSING",
        "MIX-CORRUPT-PDF",
        "MIX-BAD-DATE",
    ]
    assert batch[0]["decision"]["decision"] == "covered"
    assert batch[1]["decision"]["route"] == "human_review"
    assert batch[2]["decision"]["route"] == "human_review"
    assert batch[3]["status"] == "failed"


def test_all_dev_eval_and_probe_outputs_match_decision_output_schema(
    repo_root: Path,
    synthetic_dataset_dir: Path,
) -> None:
    schema = json.loads(
        (repo_root / "contracts" / "decision-output.schema.json").read_text(encoding="utf-8")
    )
    validator = Draft202012Validator(schema)

    # 1. Dev split
    for cid in ("CLM-SYN-001", "CLM-SYN-002", "CLM-SYN-003", "CLM-SYN-004"):
        res = run_claim_pipeline(synthetic_dataset_dir / "claims.json", claim_id=cid)
        assert res.decision is not None
        errs = list(validator.iter_errors(res.decision.model_dump()))
        assert errs == [], f"{cid} schema errors: {errs}"

    # 2. Eval split
    eval_claims = repo_root / "data" / "eval-split" / "claims.json"
    for idx in range(1, 9):
        cid = f"EVAL-00{idx}"
        res = run_claim_pipeline(eval_claims, claim_id=cid)
        assert res.decision is not None
        errs = list(validator.iter_errors(res.decision.model_dump()))
        assert errs == [], f"{cid} schema errors: {errs}"

    # 3. Robustness Group D claim probes
    for idx in range(1, 8):
        cpath = repo_root / "data" / "robustness-split" / "claims" / f"D0{idx}" / "claim.json"
        res = run_claim_pipeline(cpath)
        assert res.decision is not None
        errs = list(validator.iter_errors(res.decision.model_dump()))
        assert errs == [], f"D0{idx} schema errors: {errs}"
