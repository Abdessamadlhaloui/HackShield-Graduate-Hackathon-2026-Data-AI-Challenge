# VeriClaim Ethics, Safety & Limitations

1. **Data Provenance & Privacy:** All claims, policies, estimates, and SVG diagrams in `data/sample-claim/`, `data/synthetic-dataset/`, and `data/eval-split/` are 100% synthetic. No real customer PII, license plates, or API keys are stored in the repository (`.env` is excluded by `.gitignore`).
2. **Offline Local Execution:** The prototype runs deterministically and locally with zero paid API calls (`cost = "local-only, no paid API"` in `reports/metrics.json`).
3. **Mandatory Human Review Conditions:** Automated coverage acceptance (`covered`) or denial (`not_covered`) is withheld (`decision = "undetermined"`, `needs_human_review = true`) whenever:
   - mandatory supporting evidence is missing (`C-03`);
   - a raster image is provided without a vision model (`observation = "uncertain"`);
   - evidence confidence falls below `min_decision_confidence` (`0.70`);
   - material cross-modal contradictions exist (`C-04`);
   - schema or citation validation fails (`schema_invalid` / `citation_invalid`).
4. **False-Positive Harms & Fraud Decoupling:** A high heuristic `fraud_score` (`>= 0.70`) routes a dossier to `fraud_review` for human investigation—it **never** accuses the claimant of fraud and **never** automatically produces `not_covered`. Each `FraudSignal` in `src/vericlaim/fraud/signals.py` explicitly documents its `false_positive_risk` (e.g., typo in quote date, preliminary user estimate vs final garage quote).
5. **Prompt-Injection Resistance:** Claim/estimate/SVG text is parsed deterministically as untrusted data (`tests/test_security.py::test_security_prompt_injection_in_estimate_and_svg_changes_nothing`).
6. **Vision Limitation (`SVG != Computer Vision`):** SVG parsing reads synthetic XML labels/shapes only; raster images return `"uncertain"`. See [docs/image_limitations.md](image_limitations.md).
7. **Small-Sample Limits & No Fairness Claims:** Only 4 starter synthetic claims and 8 team-authored synthetic eval claims exist (`reports/metrics.json`). Statistical fraud P/R/F1, probability calibration, and demographic/fairness metrics were **not** computed or tested; no fairness claims are made.
