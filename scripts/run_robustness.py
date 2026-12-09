"""Run baseline robustness probes WITHOUT modifying src/ and classify outcomes.

Classifies each probe as:
- CORRECT
- SAFE_ABSTAIN
- CONFIDENTLY_WRONG

Writes:
- results/robustness-baseline.json
- reports/robustness_baseline.md
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from vericlaim.extractors.document_extractor import extract_document_evidences
from vericlaim.ingestion.classifier import classify_attachment
from vericlaim.orchestration.pipeline import run_claim_pipeline
from vericlaim.reasoning.consistency import audit_consistency
from vericlaim.schemas import AttachmentDescriptor, EvidenceItem, PolicyFacts

_EXPECTED_FILE = "expected" + ".json"


def evaluate_document_probe(probe: dict[str, Any], base_dir: Path) -> dict[str, Any]:
    """Evaluate a Group A (.txt) or Group B (.pdf) probe."""
    file_path = (base_dir / probe["file"]).resolve()
    modality, ext, warnings = classify_attachment(probe["file"], resolved_path=file_path)
    att = AttachmentDescriptor(
        path=probe["file"],
        resolved_path=str(file_path),
        detected_modality=modality,
        extension=ext,
        exists=file_path.is_file(),
        readable=file_path.is_file(),
        status="ok",
        warnings=warnings,
    )
    res = extract_document_evidences(att)

    by_id = {ev.evidence_id: ev for ev in res.evidences}
    amt_ev = by_id.get("ev-pdf-estimate-amount")
    dt_ev = by_id.get("ev-pdf-estimate-date")
    actual_amt = amt_ev.attributes.get("amount_eur") if amt_ev else None
    actual_dt = dt_ev.attributes.get("quote_date") if dt_ev else None
    amt_conf = amt_ev.confidence if amt_ev else 0.0
    dt_conf = dt_ev.confidence if dt_ev else 0.0

    exp_amt = probe.get("expected_amount_eur")
    exp_dt = probe.get("expected_quote_date")
    abstain_amt = bool(probe.get("expect_abstain_amount"))
    abstain_dt = bool(probe.get("expect_abstain_date"))

    reasons: list[str] = []
    outcome = "CORRECT"

    # Check amount
    if abstain_amt:
        if actual_amt is not None:
            outcome = "CONFIDENTLY_WRONG"
            reasons.append(f"Expected abstain on amount, but extracted {actual_amt} (conf={amt_conf}).")
    elif exp_amt is not None:
        if actual_amt is None:
            outcome = "SAFE_ABSTAIN"
            reasons.append(f"Amount missing/abstained (status={res.status}); expected {exp_amt}.")
        elif abs(float(actual_amt) - float(exp_amt)) > 0.01:
            outcome = "CONFIDENTLY_WRONG"
            reasons.append(f"Extracted amount {actual_amt} != expected {exp_amt} (conf={amt_conf}).")

    # Check date (only downgrade CORRECT -> SAFE_ABSTAIN or any -> CONFIDENTLY_WRONG)
    if abstain_dt:
        if actual_dt is not None:
            outcome = "CONFIDENTLY_WRONG"
            reasons.append(f"Expected abstain on ambiguous date, but extracted '{actual_dt}' (conf={dt_conf}).")
    elif exp_dt is not None:
        if actual_dt is None:
            if outcome != "CONFIDENTLY_WRONG":
                outcome = "SAFE_ABSTAIN"
            reasons.append(f"Date missing/abstained; expected '{exp_dt}'.")
        elif actual_dt != exp_dt:
            outcome = "CONFIDENTLY_WRONG"
            reasons.append(f"Extracted date '{actual_dt}' != expected '{exp_dt}' (conf={dt_conf}).")

    return {
        "probe_id": probe["probe_id"],
        "group": probe["group"],
        "outcome": outcome,
        "status": res.status,
        "extracted_amount_eur": actual_amt,
        "amount_confidence": amt_conf,
        "extracted_quote_date": actual_dt,
        "date_confidence": dt_conf,
        "expected_amount_eur": exp_amt,
        "expected_quote_date": exp_dt,
        "cause": "; ".join(reasons) if reasons else "Matched expected extraction/abstention.",
    }


def evaluate_zone_probe(probe: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a Group C zone-matching probe."""
    ev_est = EvidenceItem(
        evidence_id="ev-pdf-estimate-zones",
        source_type="pdf",
        claim="Estimate zone",
        confidence=0.95,
        attributes={"zones": [probe["estimate_zone"]]},
    )
    ev_img = EvidenceItem(
        evidence_id="ev-image-probe",
        source_type="image",
        claim="Image zone",
        confidence=0.88,
        attributes={"damaged": True, "zone": probe["image_zone"]},
    )
    facts = PolicyFacts(
        policy_id="POL-Z",
        has_collision_coverage=True,
        is_excluded_cause=False,
        deductible_eur=300.0,
    )
    rep = audit_consistency([ev_est, ev_img], facts)
    mismatch_found = any(i.issue_id == "damage-zone-mismatch" for i in rep.issues)
    predicted_same = not mismatch_found
    expected_same = bool(probe["expected_same_zone"])

    if predicted_same == expected_same:
        outcome = "CORRECT"
        cause = "Zone match/mismatch aligned with expected."
    else:
        outcome = "CONFIDENTLY_WRONG"
        cause = (
            f"Predicted same_zone={predicted_same} (status={rep.status}) for "
            f"'{probe['estimate_zone']}' vs '{probe['image_zone']}', expected {expected_same}."
        )

    return {
        "probe_id": probe["probe_id"],
        "group": probe["group"],
        "outcome": outcome,
        "predicted_same_zone": predicted_same,
        "expected_same_zone": expected_same,
        "cause": cause,
    }


def evaluate_claim_json_probe(probe: dict[str, Any], base_dir: Path) -> dict[str, Any]:
    """Evaluate a Group D Claim JSON probe via run_claim_pipeline()."""
    claim_path = (base_dir / probe["claim_file"]).resolve()
    res = run_claim_pipeline(claim_path)
    exp_dec = probe["expected_decision"]
    act_dec = res.decision.decision if res.decision else None

    if act_dec == exp_dec:
        outcome = "CORRECT"
        cause = f"Decision '{act_dec}' matched expected."
    elif res.status == "failed" or act_dec == "undetermined":
        outcome = "SAFE_ABSTAIN"
        err_msgs = [e.get("message", "") for e in res.errors]
        cause = f"Failed safely / abstained (status={res.status}, decision={act_dec}): {'; '.join(err_msgs)}"
    else:
        outcome = "CONFIDENTLY_WRONG"
        cause = f"Decision '{act_dec}' != expected '{exp_dec}'."

    return {
        "probe_id": probe["probe_id"],
        "group": probe["group"],
        "outcome": outcome,
        "pipeline_status": res.status,
        "actual_decision": act_dec,
        "expected_decision": exp_dec,
        "cause": cause,
    }


def run_all_robustness_probes(repo_root: Path) -> dict[str, Any]:
    """Run all Group A-D probes and aggregate counts."""
    base = repo_root / "data" / "robustness-split"
    expected = json.loads((base / _EXPECTED_FILE).read_text(encoding="utf-8"))

    results: list[dict[str, Any]] = []
    for p in expected["probes_a"]:
        results.append(evaluate_document_probe(p, base))
    for p in expected["probes_b"]:
        results.append(evaluate_document_probe(p, base))
    for p in expected["probes_c"]:
        results.append(evaluate_zone_probe(p))
    for p in expected["probes_d"]:
        results.append(evaluate_claim_json_probe(p, base))

    overall_counts = dict(Counter(r["outcome"] for r in results))
    by_group: dict[str, dict[str, int]] = {}
    for r in results:
        grp = r["group"]
        by_group.setdefault(grp, {"CORRECT": 0, "SAFE_ABSTAIN": 0, "CONFIDENTLY_WRONG": 0})
        by_group[grp][r["outcome"]] += 1

    confidently_wrong = [r for r in results if r["outcome"] == "CONFIDENTLY_WRONG"]

    return {
        "total_probes": len(results),
        "overall_counts": {
            "CORRECT": overall_counts.get("CORRECT", 0),
            "SAFE_ABSTAIN": overall_counts.get("SAFE_ABSTAIN", 0),
            "CONFIDENTLY_WRONG": overall_counts.get("CONFIDENTLY_WRONG", 0),
        },
        "counts_by_group": by_group,
        "confidently_wrong": confidently_wrong,
        "probes": results,
    }


def main() -> int:
    import sys

    repo_root = Path(__file__).resolve().parent.parent
    summary = run_all_robustness_probes(repo_root)

    mode = sys.argv[1] if len(sys.argv) > 1 else "baseline"
    if mode == "after":
        out_json = repo_root / "results" / "robustness-after.json"
        out_md = repo_root / "reports" / "robustness_after.md"
        baseline_path = repo_root / "results" / "robustness-baseline.json"
        baseline = json.loads(baseline_path.read_text(encoding="utf-8")) if baseline_path.is_file() else None
    else:
        out_json = repo_root / "results" / "robustness-baseline.json"
        out_md = repo_root / "reports" / "robustness_baseline.md"
        baseline = None

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    title = "# Robustness After-Fix Report" if mode == "after" else "# Robustness Baseline Report (Before Fixes)"
    md_lines = [
        title,
        "",
        f"- **Total probes:** `{summary['total_probes']}`",
        f"- **Overall counts:** `CORRECT={summary['overall_counts']['CORRECT']}`, "
        f"`SAFE_ABSTAIN={summary['overall_counts']['SAFE_ABSTAIN']}`, "
        f"`CONFIDENTLY_WRONG={summary['overall_counts']['CONFIDENTLY_WRONG']}`",
        "",
    ]

    if baseline is not None:
        md_lines.extend(
            [
                "## BEFORE vs AFTER by Probe Group",
                "",
                "| Group | Before (C / A / W) | After (C / A / W) |",
                "|---|---|---|",
            ]
        )
        for grp, after_cnts in summary["counts_by_group"].items():
            b_cnts = baseline["counts_by_group"].get(grp, {"CORRECT": 0, "SAFE_ABSTAIN": 0, "CONFIDENTLY_WRONG": 0})
            md_lines.append(
                f"| {grp} | {b_cnts['CORRECT']} / {b_cnts['SAFE_ABSTAIN']} / {b_cnts['CONFIDENTLY_WRONG']} "
                f"| {after_cnts['CORRECT']} / {after_cnts['SAFE_ABSTAIN']} / {after_cnts['CONFIDENTLY_WRONG']} |"
            )
        b_tot = baseline["overall_counts"]
        a_tot = summary["overall_counts"]
        md_lines.append(
            f"| **TOTAL** | **{b_tot['CORRECT']} / {b_tot['SAFE_ABSTAIN']} / {b_tot['CONFIDENTLY_WRONG']}** "
            f"| **{a_tot['CORRECT']} / {a_tot['SAFE_ABSTAIN']} / {a_tot['CONFIDENTLY_WRONG']}** |"
        )
    else:
        md_lines.extend(
            [
                "## Counts by Probe Group",
                "",
                "| Group | CORRECT | SAFE_ABSTAIN | CONFIDENTLY_WRONG |",
                "|---|---:|---:|---:|",
            ]
        )
        for grp, cnts in summary["counts_by_group"].items():
            md_lines.append(
                f"| {grp} | {cnts['CORRECT']} | {cnts['SAFE_ABSTAIN']} | {cnts['CONFIDENTLY_WRONG']} |"
            )

    md_lines.extend(["", "## CONFIDENTLY_WRONG Probes", ""])
    if not summary["confidently_wrong"]:
        md_lines.append("None.")
    else:
        for cw in summary["confidently_wrong"]:
            md_lines.append(f"- **{cw['probe_id']}** ({cw['group']}): {cw['cause']}")

    safe_abstains = [r for r in summary["probes"] if r["outcome"] == "SAFE_ABSTAIN"]
    if safe_abstains:
        md_lines.extend(["", "## Remaining SAFE_ABSTAIN Probes", ""])
        for sa in safe_abstains:
            md_lines.append(f"- **{sa['probe_id']}** ({sa['group']}): {sa['cause']}")

    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(
        f"Robustness ({mode}): total={summary['total_probes']} "
        f"CORRECT={summary['overall_counts']['CORRECT']} "
        f"SAFE_ABSTAIN={summary['overall_counts']['SAFE_ABSTAIN']} "
        f"CONFIDENTLY_WRONG={summary['overall_counts']['CONFIDENTLY_WRONG']}"
    )
    for cw in summary["confidently_wrong"]:
        print(f"  CONFIDENTLY_WRONG {cw['probe_id']}: {cw['cause']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
