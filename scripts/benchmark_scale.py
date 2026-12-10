"""Generate and benchmark 200 synthetic claims in a temporary directory."""

from __future__ import annotations

import json
import shutil
import statistics
import tempfile
import time
from pathlib import Path

from vericlaim.orchestration.pipeline import run_claim_pipeline


def _percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((p / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 3)


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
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
        for i in range(200):
            template = dict(base_claims[i % len(base_claims)])
            template["claim_id"] = f"SCALE-{i + 1:03d}"
            scaled_claims.append(template)

        claims_path = syn_dst / "claims.json"
        policies_path = syn_dst / "policies.json"
        claims_path.write_text(json.dumps(scaled_claims), encoding="utf-8")

        latencies_ms: list[float] = []
        ok_count = 0
        for item in scaled_claims:
            t0 = time.perf_counter()
            res = run_claim_pipeline(claims_path, claim_id=item["claim_id"], policies_path=policies_path)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(round(dt_ms, 3))
            if res.decision is not None:
                ok_count += 1

        first_20_mean = round(statistics.mean(latencies_ms[:20]), 3)
        last_20_mean = round(statistics.mean(latencies_ms[-20:]), 3)
        summary = {
            "total_claims": len(scaled_claims),
            "completed_with_decision": ok_count,
            "mean_ms": round(statistics.mean(latencies_ms), 3),
            "median_ms": round(statistics.median(latencies_ms), 3),
            "p95_ms": _percentile(latencies_ms, 95),
            "first_20_mean_ms": first_20_mean,
            "last_20_mean_ms": last_20_mean,
            "slowdown_ratio_last20_vs_first20": round(last_20_mean / max(first_20_mean, 0.001), 3),
        }
        print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
