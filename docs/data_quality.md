# VeriClaim Data Quality Audit

Audit of datasets present in `data/sample-claim/`, `data/synthetic-dataset/`, `data/eval-split/`, and `data/vehide/`.

| Dataset / Item | Finding | Classification | Impact & Handling |
|---|---|---|---|
| `data/sample-claim/claim.json` vs `data/synthetic-dataset/claims.json` | Two incompatible input JSON schemas (inline `policy` + `{type, path}` vs `policy_id` + string paths). | **OBSERVED** | Handled by unified `load_claim()` normalizer (`src/vericlaim/ingestion/loader.py`). |
| `data/sample-claim/claim.json` | `repair-estimate.txt` is declared with `"type": "pdf"`. | **OBSERVED** | `classify_attachment()` sniffs real extension/content (`text`) and logs a declared-vs-actual warning. |
| `data/synthetic-dataset/claims.json` (`CLM-SYN-002`) | Repair estimate is absent; only `damage-front-bumper.svg` (showing no notable damage) is attached. | **OBSERVED** | Consistency auditor flags `missing_evidence` (`ambiguous`), routing to `human_review` (`C-03`) with `0.0` fraud penalty. |
| `data/synthetic-dataset/claims.json` (`CLM-SYN-003`) | Reuses `../sample-claim/repair-estimate.txt` (`1850 EUR`, `2026-11-18`) against claimed `9800 EUR` and incident `2026-11-25`. | **OBSERVED** | Triggers `amount-mismatch` and `estimate-predates-incident` (`fraud_score=0.75`, `fraud_review`, `C-01`, `C-04`). |
| `data/synthetic-dataset/claims.json` (`CLM-SYN-004`) | Reuses `../sample-claim/repair-estimate.txt` (`1850 EUR`, `2026-11-18`) on a `mechanical_failure` claim (`3100 EUR`, `2026-11-28`). | **OBSERVED** | Excluded cause (`C-02`) short-circuits collision-estimate cross-checks so `CLM-SYN-004` declines cleanly (`not_covered`, `low` fraud). |
| `data/eval-split/` (`EVAL-001`..`008`) | Team-authored synthetic cases created after rule development; small sample (`N=8`). | **OBSERVED** | Explicitly disclosed in `data/eval-split/README.md` as non-independent; tests rule generalization only. |
| `data/vehide/README.md` | Only `README.md` is present; no Kaggle VehiDE images are downloaded locally. | **OBSERVED** | Core pipeline runs offline without VehiDE; raster images remain `"uncertain"`. |
| Synthetic SVG & clean `.txt` estimates | Clean synthetic structure does not reflect noisy OCR, blurry smartphone photos, or real-world variance. | **POSSIBLE RISK** | Real deployments would require calibrated CV/OCR models and human review thresholds. |
| Real-world raster photos, multi-page scanned PDFs, and audio statements | No real-world JPEG/PNG damage photos, scanned PDFs, or `.wav`/`.mp3` claim recordings exist in the repository. | **NOT CHECKED** | Raster validation was tested only on tiny generated PNGs and corrupt bytes in `tmp_path`; audio was not tested. |
