"""Evaluate CLM-SYN-001..004 and CLM-DEMO-001 against expected reference outputs.

Writes:
- results/case-results.json
- results/example-decision.json (from CLM-SYN-001)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from vericlaim.evidence.citation_validator import validate_decision_citations
from vericlaim.orchestration.pipeline import run_claim_pipeline
from vericlaim.policy.clause_loader import parse_policy_clauses
from vericlaim.reporting.exporter import export_decision_json


def _compare_demo_evidence_store(
    actual_store: dict[str, Any],
    expected_store: dict[str, Any],
) -> dict[str, Any]:
    actual_ids = [ev["evidence_id"] for ev in actual_store.get("evidences", [])]
    expected_ids = [ev["evidence_id"] for ev in expected_store.get("evidences", [])]
    return {
        "actual_evidence_count": len(actual_ids),
        "expected_evidence_count": len(expected_ids),
        "actual_evidence_ids": actual_ids,
        "expected_evidence_ids": expected_ids,
        "actual_fraud_score": actual_store["fraud"]["score"],
        "expected_fraud_score": expected_store["fraud"]["score"],
        "consistency_match": (
            actual_store["consistency"]["status"] == expected_store["consistency"]["status"]
        ),
        "notes": (
            "Actual pipeline extracts richer granular form/estimate/contract items "
            "(13 vs 6 items), uses deterministic heuristic fraud score 0.0 (vs 0.12 demo "
            "placeholder), and normalizes image IDs from filenames (ev-image-left-side vs "
            "ev-image-left-side-damage)."
        ),
    }


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    synthetic_dir = repo_root / "data" / "synthetic-dataset"
    sample_dir = repo_root / "data" / "sample-claim"
    results_dir = repo_root / "results"
    evidence_dir = results_dir / "evidence-stores"
    results_dir.mkdir(parents=True, exist_ok=True)

    expected_list = json.loads((synthetic_dir / "expected-results.json").read_text(encoding="utf-8"))
    clauses = parse_policy_clauses(synthetic_dir / "contracts" / "auto-policy-synthetic.md")
    claims_path = synthetic_dir / "claims.json"

    cases_report: list[dict[str, Any]] = []
    syn_001_decision = None

    for expected in expected_list:
        cid = expected["claim_id"]
        res = run_claim_pipeline(claims_path, claim_id=cid, evidence_store_dir=evidence_dir)
        assert res.decision is not None and res.evidence_store is not None
        dec = res.decision
        if cid == "CLM-SYN-001":
            syn_001_decision = dec

        cit_ok, cit_errors = validate_decision_citations(dec, res.evidence_store, clauses)
        decision_pass = dec.decision == expected["coverage_decision"]
        route_pass = dec.route == expected["route"]
        fraud_pass = dec.fraud_band == expected["fraud_risk"]
        clauses_pass = all(c in dec.citations.clause_ids for c in expected["required_citations"])
        expected_eligible = 1550.0 if cid == "CLM-SYN-001" else None
        eligible_pass = dec.eligible_amount_eur == expected_eligible

        mismatches: list[str] = []
        if not decision_pass:
            mismatches.append(f"decision: {dec.decision} != {expected['coverage_decision']}")
        if not route_pass:
            mismatches.append(f"route: {dec.route} != {expected['route']}")
        if not fraud_pass:
            mismatches.append(f"fraud_band: {dec.fraud_band} != {expected['fraud_risk']}")
        if not clauses_pass:
            mismatches.append(
                f"clauses: {dec.citations.clause_ids} missing {expected['required_citations']}"
            )
        if not cit_ok:
            mismatches.append(f"invalid citations: {[e.message for e in cit_errors]}")
        if not eligible_pass:
            mismatches.append(f"eligible_amount: {dec.eligible_amount_eur} != {expected_eligible}")

        cases_report.append(
            {
                "claim_id": cid,
                "actual_output": dec.model_dump(),
                "expected_output": expected,
                "checks": {
                    "decision_pass": decision_pass,
                    "route_pass": route_pass,
                    "fraud_band_pass": fraud_pass,
                    "clauses_pass": clauses_pass,
                    "citations_valid": cit_ok,
                    "eligible_amount_pass": eligible_pass,
                },
                "processing_time_ms": round(sum(res.stage_timings_ms.values()), 3),
                "mismatch_explanation": "; ".join(mismatches) if mismatches else "none",
            }
        )

    # Compare CLM-DEMO-001 EvidenceStore against expected-evidence-store.json
    demo_res = run_claim_pipeline(sample_dir / "claim.json", evidence_store_dir=evidence_dir)
    assert demo_res.decision is not None and demo_res.evidence_store is not None
    expected_demo_store = json.loads(
        (sample_dir / "expected-evidence-store.json").read_text(encoding="utf-8")
    )
    demo_diff = _compare_demo_evidence_store(
        demo_res.evidence_store.model_dump(exclude_none=True),
        expected_demo_store,
    )

    payload = {
        "synthetic_cases": cases_report,
        "demo_claim": {
            "claim_id": demo_res.claim_id,
            "actual_output": demo_res.decision.model_dump(),
            "processing_time_ms": round(sum(demo_res.stage_timings_ms.values()), 3),
            "evidence_store_comparison": demo_diff,
        },
    }

    out_cases = results_dir / "case-results.json"
    out_cases.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if syn_001_decision is not None:
        export_decision_json(syn_001_decision, results_dir / "example-decision.json")

    for row in cases_report:
        print(
            f"{row['claim_id']}: decision={row['actual_output']['decision']} "
            f"route={row['actual_output']['route']} "
            f"fraud={row['actual_output']['fraud_score']} ({row['actual_output']['fraud_band']}) "
            f"clauses={row['actual_output']['citations']['clause_ids']} "
            f"eligible={row['actual_output']['eligible_amount_eur']} "
            f"all_pass={all(row['checks'].values())} "
            f"time_ms={row['processing_time_ms']}"
        )
    print(f"CLM-DEMO-001 EvidenceStore diff: {json.dumps(demo_diff)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
