# VeriClaim Error Analysis

- **Git commit:** `baa1ef254a2b90b56c87b00e08cbe3a13bf71a81`
- **Development checks (`CLM-SYN-001`..`004`):** decision accuracy = `1.0`, routing accuracy = `1.0`
- **Team-authored second dev set (`EVAL-001`..`008`):** decision accuracy = `1.0`, routing accuracy = `1.0`
- **Robustness probes (`data/robustness-split/`):** `total=49`, `CORRECT=49`, `SAFE_ABSTAIN=0`, `CONFIDENTLY_WRONG=0`
- **Scale test (`200` synthetic claims):** mean `6.001 ms`, median `6.013 ms`, p95 `8.694 ms`

## Mismatches (Dev & Team-Authored Eval)

No mismatches observed across the 4 development cases or 8 team-authored eval cases.

## Remaining Robustness Gaps & Causes

- Scanned image-only PDFs (B03) and raster PNG/JPEG photos return low_quality / observation='uncertain' (needs_human_review) because no OCR or computer-vision model is configured.
- Non-EUR currencies (MAD, USD) and pre-tax-only (HT) estimates abstain safely with low_quality rather than guessing EUR totals.
- Ambiguous slash dates (e.g. 03/04/2026) and unrecognized vehicle-part wording fall back to ambiguous (human_review).
- data/robustness-split/ is team-authored for format-variation testing, not an independent external benchmark.

## Scope & Limitations

- `data/eval-split/` and `data/robustness-split/` are team-authored synthetic cases, not independent external benchmarks.
- Fraud precision/recall/F1 and calibration are not measured.
