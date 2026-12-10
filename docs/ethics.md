# VeriClaim Ethics, Safety & Limitations

1. **Data Provenance & Synthetic Scope:** All datasets in `data/sample-claim/` (`1` case), `data/synthetic-dataset/` (`4` cases), `data/eval-split/` (`8` cases), and `data/robustness-split/` (`49` probes) are 100% synthetic. **All test sets (`eval-split` and `robustness-split`) are team-authored**, not independent external benchmarks. Zero real customer PII or API keys are stored.
2. **Offline Local Execution:** Runs locally with zero paid APIs (`cost = "local-only, no paid API"` in `reports/metrics.json`).
3. **Mandatory Human Review Conditions:** Automated acceptance/denial is withheld (`decision = "undetermined"`, `needs_human_review = true`) when:
   - mandatory supporting evidence is missing (`C-03`);
   - a scanned image-only PDF (`B03`) or raster photo (`observation = "uncertain"`) is provided without OCR/CV;
   - a date is ambiguous (`03/04/2026`), currency is non-EUR (`MAD`, `USD`), only HT is provided, totals conflict, or coverage/zone wording is unknown;
   - evidence confidence `< 0.70`, material contradictions exist (`C-04`), or schema/citation validation fails.
4. **False-Positive Harms & Fraud Decoupling:** High heuristic `fraud_score` (`>= 0.70`) routes to `fraud_review`—never accuses the claimant and never auto-declines coverage. Each `FraudSignal` documents `false_positive_risk`.
5. **Prompt-Injection Resistance:** Verified in `tests/test_security.py` and `A33` (`results/robustness-after.json`).
6. **Vision Limitation (`SVG != Computer Vision`):** See [docs/image_limitations.md](image_limitations.md).
7. **Small-Sample Limits & No Fairness Claims:** Statistical fraud P/R/F1, probability calibration, and fairness metrics are not computed or claimed (`reports/metrics.json`).
