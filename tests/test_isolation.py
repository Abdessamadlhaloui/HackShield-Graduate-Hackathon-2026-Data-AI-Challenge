"""Isolation tests ensuring expected references never leak into src/vericlaim and arbitrate() remains blind."""

from __future__ import annotations

import inspect
from pathlib import Path

from vericlaim.config import VeriClaimConfig
from vericlaim.decision.arbitrator import arbitrate
from vericlaim.orchestration import pipeline as pipeline_mod
from vericlaim.schemas import (
    ConsistencyReport,
    EvidenceStore,
    FraudAssessment,
    PolicyClause,
    PolicyFacts,
)

FORBIDDEN_REF_STRINGS = (
    "expected-results",
    "expected.json",
    "expected-evidence-store",
)


def test_no_expected_reference_strings_in_src_vericlaim(repo_root: Path) -> None:
    src_pkg = repo_root / "src" / "vericlaim"
    for py_file in src_pkg.rglob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        for needle in FORBIDDEN_REF_STRINGS:
            assert needle not in content, f"Forbidden reference '{needle}' found in {py_file}"


def test_arbitrate_signature_and_pipeline_call_receive_only_validated_models(
    synthetic_dataset_dir: Path,
    monkeypatch,
) -> None:
    sig = inspect.signature(arbitrate)
    for name, param in sig.parameters.items():
        ann = str(param.annotation)
        assert "Path" not in ann
        assert "bytes" not in ann
        assert "str" not in ann
        assert "dir" not in name.lower()

    captured_calls: list[tuple[tuple, dict]] = []
    real_arbitrate = arbitrate

    def _spy_arbitrate(*args, **kwargs):
        captured_calls.append((args, kwargs))
        return real_arbitrate(*args, **kwargs)

    monkeypatch.setattr(pipeline_mod, "arbitrate", _spy_arbitrate)
    res = pipeline_mod.run_claim_pipeline(
        synthetic_dataset_dir / "claims.json",
        claim_id="CLM-SYN-001",
    )
    assert res.status == "completed"
    assert len(captured_calls) == 1

    args, kwargs = captured_calls[0]
    all_args = list(args) + list(kwargs.values())
    assert not any(isinstance(a, (Path, bytes, str)) for a in all_args)
    assert isinstance(args[0], EvidenceStore)
    assert isinstance(args[1], list) and all(isinstance(c, PolicyClause) for c in args[1])
    assert isinstance(args[2], PolicyFacts)
    assert isinstance(args[3], ConsistencyReport)
    assert isinstance(args[4], FraudAssessment)
    assert isinstance(kwargs.get("config"), VeriClaimConfig)


def test_only_evaluate_and_run_cases_scripts_reference_expected_files(repo_root: Path) -> None:
    allowed = {
        (repo_root / "scripts" / "evaluate.py").resolve(),
        (repo_root / "scripts" / "run_cases.py").resolve(),
    }
    offenders: list[str] = []
    for folder in (repo_root / "src", repo_root / "scripts"):
        for py_file in folder.rglob("*.py"):
            if py_file.resolve() in allowed:
                continue
            content = py_file.read_text(encoding="utf-8")
            for needle in FORBIDDEN_REF_STRINGS:
                if needle in content:
                    offenders.append(f"{py_file}: {needle}")
    assert offenders == [], f"Unexpected expected-file references: {offenders}"
