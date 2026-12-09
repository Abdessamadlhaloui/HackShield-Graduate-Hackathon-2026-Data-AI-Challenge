# VeriClaim Architecture & Engineering Decisions (`OfflineMinds`)

This document records locked architectural decisions, resolutions for starter-document conflicts, and uncalibrated team assumptions.

## Locked Architectural & Engineering Decisions

1. **Package Layout & Entrypoint:** Package at `src/vericlaim/` (`config`, `errors`, `schemas`, `ingestion/`, `extractors/`, `evidence/`, `policy/`, `reasoning/`, `fraud/`, `decision/`, `reporting/`, `orchestration/`), installed editable via `pyproject.toml` (`pip install -e .[dev]`), CLI `python -m vericlaim.cli` (exit codes `0` ok, `2` invalid input, `3` pipeline error).
2. **Offline Deterministic Core:** Python 3.11 (`pydantic>=2`, `jsonschema`, `pytest`, `pillow`, `pymupdf`). No frontend, database, cloud, Docker, vector DB, agent framework, or LLM calls.
3. **Dual Input Normalization:** `ingestion/loader.py` normalizes `data/sample-claim/claim.json` and `data/synthetic-dataset/claims.json` + `policies.json` into `NormalizedClaim` + `NormalizedPolicy`. Attachments are classified by real extension and content sniffing, with path-traversal/symlink escapes blocked and a 10 MB cap enforced.
4. **Canonical Error States (`errors.py`):** `invalid_input`, `missing_attachment`, `unsupported_type`, `low_quality`, `extraction_failed`, `schema_invalid`, `citation_invalid`, `needs_human_review`.
5. **Deterministic Evidence IDs:** Generated in code matching `^ev-[a-z0-9-]+$`, unique and deterministic (e.g., `ev-form-incident-date`, `ev-pdf-estimate-amount`, `ev-image-left-side`, `ev-contract-policy-coverage`).
6. **Image Limitations:** Synthetic `.svg` files are parsed safely (`<!DOCTYPE>`/`<!ENTITY>` rejected) and labeled `"synthetic SVG parsing (not computer vision)"`. Raster images are validated via Pillow only and return `observation="uncertain"` (`needs_human_review`).
7. **Blind Arbitrator:** `arbitrate(store, clauses, policy_facts, consistency, fraud, config)` accepts zero `Path`/`bytes`/raw files. `eligible_amount_eur = max(0, estimate_amount - deductible)` is computed only when `decision == "covered"`.
8. **Expected-Reference Isolation:** `expected-results.json`, `expected.json`, and `expected-evidence-store.json` may be read only by `tests/` and `scripts/evaluate.py` / `scripts/run_cases.py`, never by `src/vericlaim/`.
9. **Untrusted Data Policy:** All claim, estimate, and SVG text is treated strictly as untrusted data.

---

## Conflicts Between Starter Files & Resolutions

| Conflict | Sources | Resolution Implemented |
|---|---|---|
| Decision vocabulary | Task statement (`covered`, `not_covered`, `human_review`) vs `data/synthetic-dataset/expected-results.json` (`undetermined` + `route`) | Emit `decision` in `{"covered", "not_covered", "undetermined"}`, `route` in `{"automatic", "human_review", "fraud_review"}`, and `needs_human_review: bool`. `"undetermined"` corresponds to the `"human_review"` outcome. |
| `CLM-SYN-003` citations | `EVALUATOR_GUIDE.md` (`C-04`) vs `expected-results.json` (`["C-01", "C-04"]`) | Cite `["C-01", "C-04"]` (superset satisfying both sources). |
| Claim JSON schemas | `data/sample-claim/claim.json` (inline `policy`, `{type, path}`, `repair-estimate.txt` tagged `"pdf"`) vs `data/synthetic-dataset/claims.json` (`policy_id`, string paths) | Unified `load_claim()` normalizer + real-extension/content-sniffing `classify_attachment()` recording declared-vs-actual warnings. |
| Domain scope | DOCX §3-4 (multi-domain `auto/habitation/responsabilite/sante`) vs DOCX §6 & `contracts/evidence-store.schema.json` (`domain: "auto"`) | Scope locked to `"auto"` per `evidence-store.schema.json`. |
| Git workflow | `COLLABORATION.md` (`BendaoudHamza/Hackathon_src` `team-01`) vs team fork (`Abdessamadlhaloui/...` `BRANCH_OfflineMinds`) | Development stays on fork `BRANCH_OfflineMinds` per team setup. |

---

## Decision vs. Route Mapping

| Condition | `decision` | `route` | `needs_human_review` | `eligible_amount_eur` |
|---|---|---|---|---|
| Invalid store or `citation_invalid` | `undetermined` | `human_review` | `true` | `null` |
| Material contradictions + `fraud_band == "high"` | `undetermined` | `fraud_review` | `true` | `null` |
| Missing mandatory evidence, low confidence, `ambiguous`/`inconsistent`, or `fraud_band` in `{review, unknown}` | `undetermined` | `human_review` | `true` | `null` |
| Excluded cause (`C-02`), missing coverage, or outside policy dates | `not_covered` | `automatic` | `false` | `null` |
| Collision supported, consistent, `fraud_band == "low"`, estimate present | `covered` | `automatic` | `false` | `max(0, estimate - deductible)` |

---

## Heuristic Fraud Weights & Thresholds (UNCALIBRATED TEAM ASSUMPTIONS)

> **Warning:** Weights and thresholds in `src/vericlaim/config.py` are **UNCALIBRATED TEAM ASSUMPTIONS**. `fraud_score` is labeled `heuristic_not_calibrated_probability`, is never proof of fraud, and never auto-declines coverage.

- **Weights (`DEFAULT_FRAUD_WEIGHTS`, sum = `1.00 <= 1.0`):**
  - `estimate_predates_incident`: `0.38`
  - `cross_document_amount_mismatch`: `0.37`
  - `damage_description_mismatch`: `0.10`
  - `policy_date_anomaly`: `0.10`
  - `duplicate_attachment`: `0.05`
- **Formula & Bands:** $R = \min(1.0, \sum_i w_i s_i)$; `low < 0.30`, `review 0.30–0.69`, `high >= 0.70`, `unknown` when mandatory evidence is missing and score `< 0.30` (missing documents add `0.0` to fraud score).
