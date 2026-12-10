# VeriClaim Architecture & Engineering Decisions (`OfflineMinds`)

Records locked decisions, starter-document conflict resolutions, uncalibrated assumptions, and generalization decisions added in Tasks F2–F3 (Task F5 optional vision observer was not implemented).

## Locked Architectural & Engineering Decisions

1. **Package & CLI:** `src/vericlaim/` installed editable via `pyproject.toml`, CLI `python -m vericlaim.cli` (exit codes `0`, `2`, `3`).
2. **Offline Deterministic Core:** Python 3.11 (`pydantic>=2`, `jsonschema`, `pytest`, `pillow`, `pymupdf`); no LLMs, cloud, DB, or frontend.
3. **Dual Input Normalization:** `loader.py` normalizes `sample-claim` and `synthetic-dataset` layouts; tolerates extra fields, ISO datetimes with timezone, EUR string amounts, uppercase extensions, and spaces/accents in filenames while enforcing path-traversal and 10 MB checks.
4. **Canonical Error States (`errors.py`):** `invalid_input`, `missing_attachment`, `unsupported_type`, `low_quality`, `extraction_failed`, `schema_invalid`, `citation_invalid`, `needs_human_review`.
5. **Output Contracts:** `contracts/evidence-store.schema.json` (organizer-provided, untouched) and `contracts/decision-output.schema.json` (team-authored Draft 2020-12 schema for `ClaimDecision`).
6. **Blind Arbitrator:** `arbitrate(store, clauses, policy_facts, consistency, fraud, config)` accepts zero `Path`/`bytes`/raw files.
7. **Expected-Reference Isolation:** `expected-*.json` files are read only by `tests/`, `scripts/evaluate.py`, `scripts/run_cases.py`, and `scripts/run_robustness.py`, never by `src/vericlaim/`.

## Generalization Decisions (Tasks F2–F3)

- **Ambiguous Slash Dates (`extractors/normalize.py`, `reasoning/consistency.py`):** Slash-separated dates where both day and month are `<= 12` and `day != month` (e.g., `03/04/2026`) are marked `ambiguous=True` with `confidence=0.45`, raise a warning, and route to `ambiguous` (`human_review`)—never guessed or treated as a fraud contradiction.
- **HT vs. TTC Priority & Conflicting Totals (`extractors/document_extractor.py`):** TTC/Total/Amount-due labels take priority over HT/Subtotal lines. If only HT exists, extraction returns `low_quality` (`only pre-tax amount found`). If multiple distinct EUR totals exist, all are emitted as separate `0.45`-confidence `EvidenceItem`s with a warning (never silently picked).
- **Non-EUR Currency Guard (`extractors/normalize.py`, `document_extractor.py`):** Currencies other than EUR (`MAD`, `USD`, etc.) raise a warning, trigger `low_quality`, and are never emitted as `amount_eur`.
- **FR/EN Zone Alias Map (`extractors/normalize.py`, `consistency.py`):** Canonicalizes FR/EN body parts (`portiere`/`porte`/`door`, `aile`/`fender`, `pare-chocs`/`bumper`) and positions (`avant`/`front`, `arriere`/`rear`, `gauche`/`left`, `droite`/`right`). Unrecognized wording returns `"unknown"` (`ambiguous`), never `"mismatch"`.
- **Policy Headings & Unknown Coverage (`policy/clause_loader.py`, `retriever.py`, `decision/arbitrator.py`):** Parses `## Clause C-XX`, `### C-XX`, `Clause C-XX:`, and bare `C-XX -` headings; raises `ValueError` if zero clauses parse. Coverage labels fold Unicode accents via `strip_accents()`; unknown coverage terms route to `undetermined` / `human_review`, never automatic `not_covered`.

## Conflicts Between Starter Files & Resolutions

| Conflict | Sources | Resolution Implemented |
|---|---|---|
| Decision vocabulary | Task statement (`covered`, `not_covered`, `human_review`) vs `expected-results.json` (`undetermined` + `route`) | Emit `decision` in `{"covered", "not_covered", "undetermined"}`, `route` in `{"automatic", "human_review", "fraud_review"}`, and `needs_human_review`. `"undetermined"` corresponds to `"human_review"`. |
| `CLM-SYN-003` citations | `EVALUATOR_GUIDE.md` (`C-04`) vs `expected-results.json` (`["C-01", "C-04"]`) | Cite `["C-01", "C-04"]`. |
| Claim JSON schemas | `sample-claim/claim.json` vs `synthetic-dataset/claims.json` | Unified `load_claim()` normalizer + real-extension/content-sniffing `classify_attachment()`. |
| Domain scope | DOCX §3-4 (multi-domain) vs DOCX §6 & `evidence-store.schema.json` (`"auto"`) | Scope locked to `"auto"`. |
| Git workflow | `COLLABORATION.md` (`team-01` central repo) vs fork `BRANCH_OfflineMinds` | Work remains on fork `BRANCH_OfflineMinds`. |

## Heuristic Fraud Weights & Thresholds (UNCALIBRATED TEAM ASSUMPTIONS)

> **Warning:** Weights and thresholds in `src/vericlaim/config.py` are **UNCALIBRATED TEAM ASSUMPTIONS**. `fraud_score` is `heuristic_not_calibrated_probability`, is never proof of fraud, and never auto-declines coverage.

- `estimate_predates_incident`: `0.38`, `cross_document_amount_mismatch`: `0.37`, `damage_description_mismatch`: `0.10`, `policy_date_anomaly`: `0.10`, `duplicate_attachment`: `0.05` (sum = `1.00`).
- Bands: `low < 0.30`, `review 0.30–0.69`, `high >= 0.70`, `unknown` when mandatory evidence is missing and score `< 0.30`.
