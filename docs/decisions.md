# VeriClaim Architecture & Engineering Decisions (`OfflineMinds`)

This document records locked architectural decisions and explicit team assumptions for the HackShield 2026 VeriClaim prototype.

## Locked Architectural & Engineering Decisions

1. **Package Layout & Entrypoint:** Source package lives under `src/vericlaim/` (`config`, `errors`, `schemas`, `ingestion/`, `extractors/`, `evidence/`, `policy/`, `reasoning/`, `fraud/`, `decision/`, `reporting/`, `orchestration/`), installed editable via `pyproject.toml` (`pip install -e .[dev]`) with CLI `python -m vericlaim.cli`.
2. **Offline Deterministic Core:** No frontend, database, cloud service, Docker, vector DB, agent framework, or LLM calls. Core dependencies are `pydantic>=2`, `jsonschema`, `pytest`, `pillow`, and `pymupdf`.
3. **Dual Input Normalization:** `ingestion/loader.py` normalizes both `data/sample-claim/claim.json` (inline `policy`, `{type, path}` attachments) and `data/synthetic-dataset/claims.json` (`policy_id` joined with `policies.json`, string attachments) into a single `NormalizedClaim` + `NormalizedPolicy` contract. Attachments are classified by real extension and content sniffing, with path-traversal/symlink escapes blocked.
4. **Output Vocabulary & Mapping:**
   - `decision` uses `{"covered", "not_covered", "undetermined"}` (matching `data/synthetic-dataset/expected-results.json`).
   - `route` uses `{"automatic", "human_review", "fraud_review"}` with `needs_human_review: bool`.
   - **Terminology note:** `"undetermined"` corresponds directly to the `"human_review"` coverage outcome in the high-level task statement.
   - `CLM-SYN-003` cites both `C-01` and `C-04` (satisfying both `expected-results.json` and `EVALUATOR_GUIDE.md`).
5. **Canonical Error States:** `invalid_input`, `missing_attachment`, `unsupported_type`, `low_quality`, `extraction_failed`, `schema_invalid`, `citation_invalid`, `needs_human_review`.
6. **Deterministic Evidence IDs:** Generated in code matching `^ev-[a-z0-9-]+$`, unique and reproducible (e.g., `ev-form-incident-date`, `ev-pdf-estimate-amount`, `ev-image-left-side`, `ev-contract-policy-coverage`).
7. **Image Modality Limitations:** Synthetic `.svg` files are parsed safely (`DOCTYPE`/`ENTITY` rejected) and explicitly labeled `"synthetic SVG parsing (not computer vision)"`. Raster images (`.png`/`.jpg`/`.jpeg`/`.webp`) are validated with Pillow only and return `observation = "uncertain"` requiring human review.
8. **Blind Arbitrator Isolation:** The arbitrator accepts only `(EvidenceStore, list[PolicyClause], PolicyFacts, ConsistencyReport, FraudAssessment, VeriClaimConfig)`—no file paths, raw bytes, or claim directories. `eligible_amount_eur = max(0, repair_amount - deductible)` is computed only when `decision == "covered"`.
9. **Evaluation Reference Isolation:** `expected-results.json` and `expected-evidence-store.json` may be read **only** by `tests/` and `scripts/evaluate.py`, never by `src/vericlaim/`.
10. **Untrusted Data Rule:** All claim, repair estimate, and SVG text is treated strictly as untrusted data; instructions embedded inside attachments are never executed.

---

## Heuristic Fraud Weights & Thresholds (UNCALIBRATED TEAM ASSUMPTIONS)

> **Warning:** These weights and thresholds are **UNCALIBRATED TEAM ASSUMPTIONS** for deterministic prototype demonstration. The resulting `fraud_score` is explicitly labeled `heuristic_not_calibrated_probability` and is **never** a calibrated probability of fraud, **never** proof of fraud, and **never** auto-declines coverage.

### Weights (`DEFAULT_FRAUD_WEIGHTS`, sum = `1.00 <= 1.0`)
- `estimate_predates_incident`: `0.38`
- `cross_document_amount_mismatch`: `0.37`
- `damage_description_mismatch`: `0.10`
- `policy_date_anomaly`: `0.10`
- `duplicate_attachment`: `0.05`

### Formula & Thresholds
- Score: $R = \min(1.0, \sum_i w_i \cdot s_i)$ where each signal strength $s_i \in [0, 1]$.
- `low`: `< 0.30`
- `review`: `0.30` to `0.69`
- `high`: `>= 0.70`
- `unknown`: when mandatory supporting evidence is missing (`missing_mandatory_evidence=True`) and score is `< 0.30`. Missing documents alone add `0.0` to the fraud score and route to `human_review` (`C-03`).
