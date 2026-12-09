"""Tests for policy clause parsing, vocabulary normalization, and deterministic retrieval."""

from __future__ import annotations

from pathlib import Path

from vericlaim.errors import ErrorState
from vericlaim.ingestion.loader import load_claim
from vericlaim.policy.clause_loader import (
    normalize_coverage_name,
    parse_policy_clauses,
    validate_clause_ids,
)
from vericlaim.policy.retriever import evaluate_policy_facts, retrieve_policy_clauses


def test_parse_all_five_synthetic_clauses(synthetic_dataset_dir: Path) -> None:
    contract_path = synthetic_dataset_dir / "contracts" / "auto-policy-synthetic.md"
    clauses = parse_policy_clauses(contract_path)
    assert [c.clause_id for c in clauses] == ["C-01", "C-02", "C-03", "C-04", "C-05"]
    assert "Collision damage" in clauses[0].heading
    assert "auto-policy-synthetic.md#L" in clauses[0].source_location
    assert "deductible" in clauses[4].text.lower()


def test_coverage_alias_normalization() -> None:
    assert normalize_coverage_name("dommages collision") == "collision_damage"
    assert normalize_coverage_name("collision_damage") == "collision_damage"
    assert normalize_coverage_name("vol") == "theft"
    assert normalize_coverage_name("bris de glace") == "glass"


def test_unknown_clause_id_rejected(synthetic_dataset_dir: Path) -> None:
    clauses = parse_policy_clauses(synthetic_dataset_dir / "contracts" / "auto-policy-synthetic.md")
    accepted, errors = validate_clause_ids(["C-01", "C-99"], clauses)
    assert accepted == ["C-01"]
    assert len(errors) == 1
    assert errors[0].code == ErrorState.CITATION_INVALID
    assert "C-99" in errors[0].message


def test_clause_retrieval_for_synthetic_cases_derived_from_facts(
    synthetic_dataset_dir: Path,
) -> None:
    clauses = parse_policy_clauses(synthetic_dataset_dir / "contracts" / "auto-policy-synthetic.md")
    claims_path = synthetic_dataset_dir / "claims.json"

    # CLM-SYN-001: complete covered collision -> C-01, C-05
    c1, p1, _ = load_claim(claims_path, claim_id="CLM-SYN-001")
    assert c1 is not None
    facts1 = evaluate_policy_facts(c1, p1)
    ret1 = retrieve_policy_clauses(clauses, facts1, c1.incident_type, c1.incident_description)
    assert {r.clause.clause_id for r in ret1 if r.applicable} == {"C-01", "C-05"}

    # CLM-SYN-002: missing repair estimate -> C-03
    c2, p2, _ = load_claim(claims_path, claim_id="CLM-SYN-002")
    assert c2 is not None
    facts2 = evaluate_policy_facts(c2, p2)
    ret2 = retrieve_policy_clauses(
        clauses, facts2, c2.incident_type, c2.incident_description, missing_mandatory_evidence=True
    )
    assert {r.clause.clause_id for r in ret2 if r.applicable} == {"C-03"}

    # CLM-SYN-003: timing & amount contradictions -> C-01, C-04
    c3, p3, _ = load_claim(claims_path, claim_id="CLM-SYN-003")
    assert c3 is not None
    facts3 = evaluate_policy_facts(c3, p3)
    ret3 = retrieve_policy_clauses(
        clauses, facts3, c3.incident_type, c3.incident_description, has_contradictions=True
    )
    assert {r.clause.clause_id for r in ret3 if r.applicable} == {"C-01", "C-04"}

    # CLM-SYN-004: mechanical failure without collision -> C-02
    c4, p4, _ = load_claim(claims_path, claim_id="CLM-SYN-004")
    assert c4 is not None
    facts4 = evaluate_policy_facts(c4, p4)
    ret4 = retrieve_policy_clauses(clauses, facts4, c4.incident_type, c4.incident_description)
    assert {r.clause.clause_id for r in ret4 if r.applicable} == {"C-02"}
