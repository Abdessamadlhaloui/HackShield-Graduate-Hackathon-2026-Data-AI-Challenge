"""Command-line interface for VeriClaim (python -m vericlaim.cli)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from vericlaim.errors import ErrorState
from vericlaim.ingestion.loader import list_claims
from vericlaim.orchestration.pipeline import run_claim_pipeline
from vericlaim.reporting.exporter import (
    export_decision_json,
    export_pipeline_results_json,
)
from vericlaim.schemas import PipelineResult

_DEFAULT_EVIDENCE_DIR = Path("results") / "evidence-stores"


def _exit_code_for_results(results: list[PipelineResult]) -> int:
    for res in results:
        if res.status == "failed":
            return 2
        for err in res.errors:
            code = err.get("code")
            if code in (ErrorState.SCHEMA_INVALID.value, ErrorState.CITATION_INVALID.value):
                return 3
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="vericlaim",
        description="VeriClaim offline deterministic automobile claim processor.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Run pipeline on a single claim JSON file.")
    p_run.add_argument("--claim", required=True, type=Path, help="Path to claim.json or claims.json.")
    p_run.add_argument("--claim-id", default=None, help="Claim ID when reading a claims.json array.")
    p_run.add_argument("--policies", default=None, type=Path, help="Optional policies.json path.")
    p_run.add_argument("--output", required=True, type=Path, help="Output decision JSON path.")
    p_run.add_argument(
        "--evidence-dir",
        default=_DEFAULT_EVIDENCE_DIR,
        type=Path,
        help="Directory to write per-case EvidenceStore JSON.",
    )

    p_all = sub.add_parser("run-all", help="Run pipeline on all claims in a dataset directory.")
    p_all.add_argument(
        "--dataset",
        default=Path("data") / "synthetic-dataset",
        type=Path,
        help="Dataset directory containing claims.json and policies.json.",
    )
    p_all.add_argument(
        "--output",
        default=Path("results") / "case-results.json",
        type=Path,
        help="Output JSON file for all case PipelineResults.",
    )
    p_all.add_argument(
        "--evidence-dir",
        default=_DEFAULT_EVIDENCE_DIR,
        type=Path,
        help="Directory to write per-case EvidenceStore JSON.",
    )

    p_sample = sub.add_parser("run-sample", help="Run pipeline on data/sample-claim/claim.json.")
    p_sample.add_argument(
        "--output",
        default=Path("results") / "example-decision.json",
        type=Path,
        help="Output decision JSON path.",
    )
    p_sample.add_argument(
        "--evidence-dir",
        default=_DEFAULT_EVIDENCE_DIR,
        type=Path,
        help="Directory to write per-case EvidenceStore JSON.",
    )

    args = parser.parse_args(argv)

    if args.command == "run":
        res = run_claim_pipeline(
            args.claim,
            claim_id=args.claim_id,
            policies_path=args.policies,
            evidence_store_dir=args.evidence_dir,
        )
        print(
            f"[vericlaim] {res.claim_id}: status={res.status}, "
            f"decision={res.decision.decision if res.decision else 'none'}, "
            f"route={res.decision.route if res.decision else 'none'}",
            file=sys.stderr,
        )
        if res.decision is not None:
            export_decision_json(res.decision, args.output)
        else:
            export_pipeline_results_json([res], args.output)
        return _exit_code_for_results([res])

    if args.command == "run-all":
        claims_file = args.dataset / "claims.json" if args.dataset.is_dir() else args.dataset
        policies_file = (
            args.dataset / "policies.json"
            if args.dataset.is_dir() and (args.dataset / "policies.json").is_file()
            else None
        )
        claim_ids = list_claims(claims_file)
        if not claim_ids:
            print(f"[vericlaim] No claims found in {claims_file}", file=sys.stderr)
            return 2

        results: list[PipelineResult] = []
        for cid in claim_ids:
            res = run_claim_pipeline(
                claims_file,
                claim_id=cid,
                policies_path=policies_file,
                evidence_store_dir=args.evidence_dir,
            )
            results.append(res)
            print(
                f"[vericlaim] {res.claim_id}: decision={res.decision.decision if res.decision else 'none'} "
                f"route={res.decision.route if res.decision else 'none'} "
                f"fraud={res.decision.fraud_score if res.decision else 'n/a'}",
                file=sys.stderr,
            )
        export_pipeline_results_json(results, args.output)
        return _exit_code_for_results(results)

    if args.command == "run-sample":
        sample_claim = Path("data") / "sample-claim" / "claim.json"
        res = run_claim_pipeline(sample_claim, evidence_store_dir=args.evidence_dir)
        print(
            f"[vericlaim] {res.claim_id}: decision={res.decision.decision if res.decision else 'none'} "
            f"route={res.decision.route if res.decision else 'none'} "
            f"eligible={res.decision.eligible_amount_eur if res.decision else 'n/a'}",
            file=sys.stderr,
        )
        if res.decision is not None:
            export_decision_json(res.decision, args.output)
        else:
            export_pipeline_results_json([res], args.output)
        return _exit_code_for_results([res])

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
