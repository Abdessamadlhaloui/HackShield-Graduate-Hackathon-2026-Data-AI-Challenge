# VeriClaim Data Quality Audit

Audit of `data/sample-claim/`, `data/synthetic-dataset/`, `data/eval-split/`, `data/robustness-split/`, and `data/vehide/`.

| Dataset / Item | Finding | Classification | Impact & Handling |
|---|---|---|---|
| `data/sample-claim/claim.json` vs `data/synthetic-dataset/claims.json` | Two incompatible input JSON schemas; `repair-estimate.txt` tagged `"type": "pdf"`. | **OBSERVED** | Unified `load_claim()` normalizer + `classify_attachment()` content sniffing. |
| `CLM-SYN-002`, `CLM-SYN-003`, `CLM-SYN-004` | `CLM-SYN-002` omits estimate; `CLM-SYN-003` & `004` reuse `../sample-claim/repair-estimate.txt` (`1850 EUR`, `2026-11-18`). | **OBSERVED** | `CLM-SYN-002` -> `human_review` (`C-03`); `CLM-SYN-003` -> `fraud_review` (`C-01`, `C-04`); `CLM-SYN-004` -> `not_covered` (`C-02`). |
| `data/eval-split/` (`8` cases) & `data/robustness-split/` (`49` probes) | Team-authored synthetic sets created to test rule generalization and format variations, not independent external benchmarks. | **OBSERVED** | Reported in separate blocks inside `reports/metrics.json`. |
| Robustness baseline vs. after (`results/robustness-baseline.json` -> `results/robustness-after.json`) | Baseline had `5` `CONFIDENTLY_WRONG` (`A26`, `A27`, `C02`, `C03`, `C04`) and `18` `SAFE_ABSTAIN`; after F2 fixes, `49/49` are `CORRECT` (`0` `CONFIDENTLY_WRONG`), with `A30` CRLF/newline edge case also resolved. | **OBSERVED** | Remaining gaps (`B03` scanned PDF, `A25` HT-only, `A27`/`A28` non-EUR, `A23` ambiguous date) abstain safely with `low_quality`. |
| `data/vehide/README.md` | Only `README.md` present; no Kaggle VehiDE images downloaded. | **OBSERVED** | Pipeline runs offline; raster images return `observation="uncertain"`. |
| Synthetic clean fixtures | Clean `.txt` / `.svg` formats do not reflect noisy OCR or real-world photos. | **POSSIBLE RISK** | Production use would require calibrated OCR/CV and human review. |
| Real-world raster photos, multi-page scanned PDFs with OCR, and audio statements | Not present in repository; F5 optional vision observer not implemented. | **NOT CHECKED** | Only `tmp_path` generated PNGs, corrupt PDFs, and `B03` image-only PDF were tested. |
