"""End-to-end orchestration and CLI tests."""

from __future__ import annotations

import json
from pathlib import Path

from vericlaim.cli import main as cli_main
from vericlaim.orchestration.pipeline import run_claim_pipeline


def test_e2e_success_path_demo_and_syn_001(
    sample_claim_dir: Path,
    synthetic_dataset_dir: Path,
    tmp_path: Path,
) -> None:
    ev_dir = tmp_path / "ev_stores"
    res_demo = run_claim_pipeline(sample_claim_dir / "claim.json", evidence_store_dir=ev_dir)
    assert res_demo.status == "completed"
    assert res_demo.decision is not None
    assert res_demo.decision.decision == "covered"
    assert res_demo.decision.eligible_amount_eur == 1550.0
    assert (ev_dir / "CLM-DEMO-001.json").is_file()

    res_syn1 = run_claim_pipeline(
        synthetic_dataset_dir / "claims.json",
        claim_id="CLM-SYN-001",
        evidence_store_dir=ev_dir,
    )
    assert res_syn1.status == "completed"
    assert res_syn1.decision is not None
    assert res_syn1.decision.decision == "covered"
    assert res_syn1.decision.route == "automatic"
    assert res_syn1.decision.eligible_amount_eur == 1550.0


def test_e2e_recoverable_missing_attachment_preserves_partial_evidence(tmp_path: Path) -> None:
    (tmp_path / "claim.json").write_text(
        json.dumps(
            {
                "claim_id": "CLM-MISSING",
                "incident": {
                    "date": "2026-11-20",
                    "description": "Collision.",
                    "estimated_amount_eur": 1500,
                },
                "policy": {
                    "policy_id": "POL-1",
                    "coverage": ["collision_damage"],
                    "deductible_eur": 300,
                },
                "attachments": [{"type": "pdf", "path": "missing-estimate.txt"}],
            }
        ),
        encoding="utf-8",
    )

    res = run_claim_pipeline(tmp_path / "claim.json")
    assert res.status == "completed_with_errors"
    assert res.evidence_store is not None
    assert res.decision is not None
    assert res.decision.decision == "undetermined"
    assert res.decision.route == "human_review"
    assert any(ev.attributes.get("missing") is True for ev in res.evidence_store.evidences)


def test_e2e_fatal_invalid_input_and_cli_exit_code_2(tmp_path: Path) -> None:
    bad_claim = tmp_path / "bad.json"
    bad_claim.write_text("{broken json", encoding="utf-8")
    out_file = tmp_path / "out.json"

    res = run_claim_pipeline(bad_claim)
    assert res.status == "failed"
    assert res.decision is None

    exit_code = cli_main(["run", "--claim", str(bad_claim), "--output", str(out_file)])
    assert exit_code == 2
    assert out_file.is_file()


def test_e2e_determinism_excluding_timings(synthetic_dataset_dir: Path) -> None:
    r1 = run_claim_pipeline(synthetic_dataset_dir / "claims.json", claim_id="CLM-SYN-003")
    r2 = run_claim_pipeline(synthetic_dataset_dir / "claims.json", claim_id="CLM-SYN-003")
    assert r1.model_dump(exclude={"stage_timings_ms"}) == r2.model_dump(
        exclude={"stage_timings_ms"}
    )


def test_cli_run_sample_and_run_all_exit_0(
    synthetic_dataset_dir: Path,
    tmp_path: Path,
    monkeypatch,
) -> None:
    repo_root = synthetic_dataset_dir.parent.parent
    monkeypatch.chdir(repo_root)

    sample_out = tmp_path / "example-decision.json"
    all_out = tmp_path / "case-results.json"
    ev_dir = tmp_path / "evidence-stores"

    rc1 = cli_main(["run-sample", "--output", str(sample_out), "--evidence-dir", str(ev_dir)])
    assert rc1 == 0
    assert sample_out.is_file()

    rc2 = cli_main(
        [
            "run-all",
            "--dataset",
            str(synthetic_dataset_dir),
            "--output",
            str(all_out),
            "--evidence-dir",
            str(ev_dir),
        ]
    )
    assert rc2 == 0
    all_data = json.loads(all_out.read_text(encoding="utf-8"))
    assert [item["claim_id"] for item in all_data] == [
        "CLM-SYN-001",
        "CLM-SYN-002",
        "CLM-SYN-003",
        "CLM-SYN-004",
    ]
