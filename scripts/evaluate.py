"""Offline evaluation runner for dev checks, team-authored second dev set, robustness probes, and 200-claim scale test.

This script is the only runtime reader of expected reference files.
Writes:
- reports/metrics.json
- reports/error_analysis.md
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.run_robustness import run_all_robustness_probes
from vericlaim.evidence.citation_validator import validate_citations
from vericlaim.orchestration.pipeline import run_claim_pipeline
from vericlaim.policy.clause_loader import parse_policy_clauses


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((p / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 3)


def _get_git_commit(repo_root: Path) -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or "unknown"
    except Exception:
        return "unknown"


def _evaluate_split(
    split_name: str,
    claims_path: Path,
    policies_path: Path,
    expected_path: Path,
    clauses,
    n_runs: int = 5,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    expected_items = json.loads(expected_path.read_text(encoding="utf-8"))
    n_cases = len(expected_items)

    decision_correct = 0
    route_correct = 0
    human_review_count = 0
    ev_citations_valid = 0
    ev_citations_total = 0
    cl_citations_valid = 0
    cl_citations_total = 0
    failure_count = 0
    failure_categories: dict[str, int] = defaultdict(int)

    amount_gt_total = 0
    amount_gt_match = 0
    date_gt_total = 0
    date_gt_match = 0

    claim_latencies_ms: list[float] = []
    stage_latencies: dict[str, list[float]] = defaultdict(list)
    mismatches: list[dict[str, Any]] = []

    for exp in expected_items:
        cid = exp["claim_id"]
        last_res = None
        for _ in range(n_runs):
            res = run_claim_pipeline(claims_path, claim_id=cid, policies_path=policies_path)
            total_ms = sum(res.stage_timings_ms.values())
            claim_latencies_ms.append(round(total_ms, 3))
            for st_name, st_ms in res.stage_timings_ms.items():
                stage_latencies[st_name].append(st_ms)
            last_res = res

        assert last_res is not None
        if last_res.status != "completed":
            failure_count += 1
            for err in last_res.errors:
                failure_categories[str(err.get("code", "unknown"))] += 1

        dec = last_res.decision
        store = last_res.evidence_store
        assert dec is not None and store is not None

        dec_ok = dec.decision == exp["coverage_decision"]
        rt_ok = dec.route == exp["route"]
        if dec_ok:
            decision_correct += 1
        if rt_ok:
            route_correct += 1
        if dec.needs_human_review:
            human_review_count += 1

        for ev_id in dec.citations.evidence_ids:
            ev_citations_total += 1
            ok_ev, _ = validate_citations([ev_id], [], store, clauses)
            if ok_ev:
                ev_citations_valid += 1
        for cl_id in dec.citations.clause_ids:
            cl_citations_total += 1
            ok_cl, _ = validate_citations([], [cl_id], store, clauses)
            if ok_cl:
                cl_citations_valid += 1

        clauses_ok = all(req in dec.citations.clause_ids for req in exp["required_citations"])

        if not (dec_ok and rt_ok and clauses_ok):
            mismatches.append(
                {
                    "split": split_name,
                    "claim_id": cid,
                    "expected_decision": exp["coverage_decision"],
                    "actual_decision": dec.decision,
                    "expected_route": exp["route"],
                    "actual_route": dec.route,
                    "expected_clauses": exp["required_citations"],
                    "actual_clauses": dec.citations.clause_ids,
                    "cause": dec.explanation,
                }
            )

        if exp.get("gt_estimate_amount_eur") is not None:
            amount_gt_total += 1
            est_ev = next(
                (e for e in store.evidences if e.evidence_id.startswith("ev-pdf-estimate-amount")),
                None,
            )
            if est_ev and est_ev.attributes.get("amount_eur") == exp["gt_estimate_amount_eur"]:
                amount_gt_match += 1

        if exp.get("gt_quote_date") is not None:
            date_gt_total += 1
            dt_ev = next(
                (e for e in store.evidences if e.evidence_id.startswith("ev-pdf-estimate-date")),
                None,
            )
            if dt_ev and dt_ev.attributes.get("quote_date") == exp["gt_quote_date"]:
                date_gt_match += 1

    stage_summary = {
        st: {
            "mean_ms": round(statistics.mean(vals), 3),
            "median_ms": round(statistics.median(vals), 3),
            "p95_ms": _percentile(vals, 95),
        }
        for st, vals in stage_latencies.items()
    }

    metrics = {
        "sample_size": n_cases,
        "timing_runs_per_case": n_runs,
        "decision_accuracy": round(decision_correct / n_cases, 4) if n_cases else 0.0,
        "routing_accuracy": round(route_correct / n_cases, 4) if n_cases else 0.0,
        "human_review_rate": round(human_review_count / n_cases, 4) if n_cases else 0.0,
        "evidence_citation_validity": {
            "valid": ev_citations_valid,
            "total": ev_citations_total,
            "rate": round(ev_citations_valid / ev_citations_total, 4) if ev_citations_total else 1.0,
        },
        "clause_citation_validity": {
            "valid": cl_citations_valid,
            "total": cl_citations_total,
            "rate": round(cl_citations_valid / cl_citations_total, 4) if cl_citations_total else 1.0,
        },
        "failure_rate": round(failure_count / n_cases, 4) if n_cases else 0.0,
        "failure_categories": dict(failure_categories),
        "extraction_field_accuracy": {
            "estimate_amount_eur": (
                {"matched": amount_gt_match, "total": amount_gt_total, "rate": round(amount_gt_match / amount_gt_total, 4)}
                if amount_gt_total
                else "not measured (no ground-truth field annotations in expected-results.json)"
            ),
            "quote_date": (
                {"matched": date_gt_match, "total": date_gt_total, "rate": round(date_gt_match / date_gt_total, 4)}
                if date_gt_total
                else "not measured (no ground-truth field annotations in expected-results.json)"
            ),
        },
        "latency_per_claim_ms": {
            "mean": round(statistics.mean(claim_latencies_ms), 3) if claim_latencies_ms else 0.0,
            "median": round(statistics.median(claim_latencies_ms), 3) if claim_latencies_ms else 0.0,
            "p95": _percentile(claim_latencies_ms, 95),
        },
        "latency_per_stage_ms": stage_summary,
    }
    return metrics, mismatches


def _run_scale_benchmark(repo_root: Path, hardware: dict[str, Any], n_claims: int = 200) -> dict[str, Any]:
    syn_src = repo_root / "data" / "synthetic-dataset"
    smp_src = repo_root / "data" / "sample-claim"

    with tempfile.TemporaryDirectory() as tmp:
        tmp_root = Path(tmp)
        syn_dst = tmp_root / "synthetic-dataset"
        smp_dst = tmp_root / "sample-claim"
        shutil.copytree(syn_src, syn_dst)
        shutil.copytree(smp_src, smp_dst)

        base_claims = json.loads((syn_dst / "claims.json").read_text(encoding="utf-8"))
        scaled_claims = []
        for i in range(n_claims):
            item = dict(base_claims[i % len(base_claims)])
            item["claim_id"] = f"SCALE-{i + 1:03d}"
            scaled_claims.append(item)

        claims_path = syn_dst / "claims.json"
        policies_path = syn_dst / "policies.json"
        claims_path.write_text(json.dumps(scaled_claims), encoding="utf-8")

        latencies_ms: list[float] = []
        ok_count = 0
        for item in scaled_claims:
            t0 = time.perf_counter()
            res = run_claim_pipeline(claims_path, claim_id=item["claim_id"], policies_path=policies_path)
            latencies_ms.append(round((time.perf_counter() - t0) * 1000.0, 3))
            if res.decision is not None:
                ok_count += 1

    first_20 = round(statistics.mean(latencies_ms[:20]), 3)
    last_20 = round(statistics.mean(latencies_ms[-20:]), 3)
    return {
        "sample_size": n_claims,
        "completed_with_decision": ok_count,
        "latency_ms": {
            "mean": round(statistics.mean(latencies_ms), 3),
            "median": round(statistics.median(latencies_ms), 3),
            "p95": _percentile(latencies_ms, 95),
            "first_20_mean": first_20,
            "last_20_mean": last_20,
            "slowdown_ratio_last20_vs_first20": round(last_20 / max(first_20, 0.001), 3),
        },
        "hardware": hardware,
    }


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    reports_dir = repo_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    clauses = parse_policy_clauses(
        repo_root / "data" / "synthetic-dataset" / "contracts" / "auto-policy-synthetic.md"
    )

    dev_metrics, dev_mismatches = _evaluate_split(
        "development_checks",
        repo_root / "data" / "synthetic-dataset" / "claims.json",
        repo_root / "data" / "synthetic-dataset" / "policies.json",
        repo_root / "data" / "synthetic-dataset" / "expected-results.json",
        clauses,
        n_runs=5,
    )

    eval_metrics, eval_mismatches = _evaluate_split(
        "team_authored_second_dev_set",
        repo_root / "data" / "eval-split" / "claims.json",
        repo_root / "data" / "eval-split" / "policies.json",
        repo_root / "data" / "eval-split" / "expected.json",
        clauses,
        n_runs=5,
    )

    rob_summary = run_all_robustness_probes(repo_root)
    remaining_known_gaps = [
        "Scanned image-only PDFs (B03) and raster PNG/JPEG photos return low_quality / observation='uncertain' (needs_human_review) because no OCR or computer-vision model is configured.",
        "Non-EUR currencies (MAD, USD) and pre-tax-only (HT) estimates abstain safely with low_quality rather than guessing EUR totals.",
        "Ambiguous slash dates (e.g. 03/04/2026) and unrecognized vehicle-part wording fall back to ambiguous (human_review).",
        "data/robustness-split/ is team-authored for format-variation testing, not an independent external benchmark.",
    ]
    robustness_block = {
        "total_probes": rob_summary["total_probes"],
        "CORRECT": rob_summary["overall_counts"]["CORRECT"],
        "SAFE_ABSTAIN": rob_summary["overall_counts"]["SAFE_ABSTAIN"],
        "CONFIDENTLY_WRONG": rob_summary["overall_counts"]["CONFIDENTLY_WRONG"],
        "counts_by_group": rob_summary["counts_by_group"],
        "remaining_known_gaps": remaining_known_gaps,
    }

    hardware = {
        "python_version": sys.version.split()[0],
        "os": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
    }
    scale_block = _run_scale_benchmark(repo_root, hardware=hardware, n_claims=200)

    report = {
        "git_commit": _get_git_commit(repo_root),
        "environment": hardware,
        "cost": "local-only, no paid API",
        "fraud_metrics_note": (
            "Fraud precision, recall, F1, and probability calibration are intentionally NOT computed: "
            "only 12 synthetic cases exist (4 dev + 8 team-authored eval), fraud signals are uncalibrated "
            "heuristic indicators rather than real-world adjudicated fraud labels, and statistical "
            "metrics on synthetic micro-samples would be misleading."
        ),
        "development_checks": dev_metrics,
        "team_authored_second_dev_set": eval_metrics,
        "robustness_probes": robustness_block,
        "scale_test": scale_block,
    }

    metrics_path = reports_dir / "metrics.json"
    metrics_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    all_mismatches = dev_mismatches + eval_mismatches
    lines = [
        "# VeriClaim Error Analysis",
        "",
        f"- **Git commit:** `{report['git_commit']}`",
        f"- **Development checks (`CLM-SYN-001`..`004`):** decision accuracy = `{dev_metrics['decision_accuracy']}`, routing accuracy = `{dev_metrics['routing_accuracy']}`",
        f"- **Team-authored second dev set (`EVAL-001`..`008`):** decision accuracy = `{eval_metrics['decision_accuracy']}`, routing accuracy = `{eval_metrics['routing_accuracy']}`",
        f"- **Robustness probes (`data/robustness-split/`):** `total={robustness_block['total_probes']}`, `CORRECT={robustness_block['CORRECT']}`, `SAFE_ABSTAIN={robustness_block['SAFE_ABSTAIN']}`, `CONFIDENTLY_WRONG={robustness_block['CONFIDENTLY_WRONG']}`",
        f"- **Scale test (`200` synthetic claims):** mean `{scale_block['latency_ms']['mean']} ms`, median `{scale_block['latency_ms']['median']} ms`, p95 `{scale_block['latency_ms']['p95']} ms`",
        "",
        "## Mismatches (Dev & Team-Authored Eval)",
        "",
    ]
    if not all_mismatches:
        lines.append("No mismatches observed across the 4 development cases or 8 team-authored eval cases.")
    else:
        for m in all_mismatches:
            lines.append(
                f"- **[{m['split']}] {m['claim_id']}**: expected `{m['expected_decision']}`/`{m['expected_route']}` "
                f"(clauses `{m['expected_clauses']}`), got `{m['actual_decision']}`/`{m['actual_route']}` "
                f"(clauses `{m['actual_clauses']}`). Cause: {m['cause']}"
            )

    lines.extend(["", "## Remaining Robustness Gaps & Causes", ""])
    for gap in remaining_known_gaps:
        lines.append(f"- {gap}")

    lines.extend(
        [
            "",
            "## Scope & Limitations",
            "",
            "- `data/eval-split/` and `data/robustness-split/` are team-authored synthetic cases, not independent external benchmarks.",
            "- Fraud precision/recall/F1 and calibration are not measured.",
        ]
    )
    (reports_dir / "error_analysis.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
