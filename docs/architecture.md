# VeriClaim Architecture (`src/vericlaim/`)

All descriptions below reflect the implemented offline deterministic Python 3.11 codebase.

## Pipeline Data Flow

```mermaid
flowchart TD
    A["Claim Input (claim.json or claims.json + policies.json)"] --> B["ingestion/loader.py + validator.py + classifier.py"]
    B -->|"NormalizedClaim + NormalizedPolicy"| C["extractors/form_extractor.py"]
    B -->|"text / pdf attachments"| D["extractors/document_extractor.py"]
    B -->|"svg / raster attachments"| E["extractors/image_extractor.py"]
    C --> F["policy/clause_loader.py + retriever.py"]
    D --> F
    E --> F
    F -->|"PolicyClause[] + PolicyFacts"| G["reasoning/consistency.py"]
    G -->|"ConsistencyReport"| H["fraud/signals.py + scorer.py"]
    H -->|"FraudAssessment"| I["evidence/store.py + validator.py (JSON Schema Draft 2020-12)"]
    I -->|"Validated EvidenceStore ONLY"| J["decision/arbitrator.py (Blind Arbitrator)"]
    J -->|"ClaimDecision"| K["evidence/citation_validator.py"]
    K -->|"citation_invalid -> human_review"| L["reporting/exporter.py (JSON + Draft Letter)"]
```

## Module Responsibilities

- **`config.py`**: Loads optional `.env` via stdlib only (`load_dotenv_stdlib`) and exposes `VeriClaimConfig` constants (fraud thresholds, uncalibrated weights, amount mismatch ratios, confidence cutoffs).
- **`errors.py`**: Defines `ErrorState` enum and `PipelineError` dataclass (`code`, `stage`, `message`, `details`).
- **`schemas.py`**: Pydantic v2 contracts (`NormalizedClaim`, `NormalizedPolicy`, `AttachmentDescriptor`, `EvidenceItem`, `EvidenceStore`, `PolicyClause`, `RetrievedClause`, `PolicyFacts`, `ConsistencyIssue`, `ConsistencyReport`, `FraudSignal`, `FraudAssessment`, `CitationBundle`, `ClaimDecision`, `PipelineResult`).
- **`ingestion/` (`loader.py`, `validator.py`, `classifier.py`)**: Normalizes `sample-claim` and `synthetic-dataset` layouts, blocks path traversal and symlink escapes, enforces 10 MB size cap, detects SHA-256 duplicates, and classifies attachments by extension + magic bytes/UTF-8 sniffing.
- **`extractors/` (`base.py`, `form_extractor.py`, `document_extractor.py`, `image_extractor.py`)**:
  - `form_extractor.py`: Converts form/policy fields into `ev-form-*` and `ev-contract-*` items.
  - `document_extractor.py`: Parses UTF-8 `.txt` via labelled regexes and `.pdf` via `pymupdf`; rejects empty/binary/corrupt files explicitly.
  - `image_extractor.py`: Parses `.svg` XML safely (rejects `<!DOCTYPE>`/`<!ENTITY>`) labeled `"synthetic SVG parsing (not computer vision)"`; validates raster images via Pillow and returns `observation="uncertain"` (`needs_human_review`).
- **`evidence/` (`validator.py`, `store.py`, `citation_validator.py`)**: Assembles and fail-closed validates `EvidenceStore` against `contracts/evidence-store.schema.json` (Draft 2020-12) + Pydantic + unique ID check; verifies all `ev-*` and `C-*` citations.
- **`policy/` (`clause_loader.py`, `retriever.py`)**: Parses `auto-policy-synthetic.md` (`C-01`..`C-05`) verbatim, normalizes coverage labels via `COVERAGE_ALIAS_MAP`, evaluates `PolicyFacts`, and retrieves clauses with retrieval score separate from applicability.
- **`reasoning/` (`consistency.py`, `coverage.py`)**: Compares cross-modal facts (`consistent`, `ambiguous`, `inconsistent`) and computes coverage/deductible (`eligible_amount_eur = max(0, estimate_amount - deductible)` when covered).
- **`fraud/` (`signals.py`, `scorer.py`)**: Computes 5 named heuristic signals and bounded score $R = \min(1.0, \sum w_i s_i)$ labeled `heuristic_not_calibrated_probability`.
- **`decision/` (`arbitrator.py`, `router.py`)**: Deterministic ordered arbitration rules (1–5) and routing (`automatic`, `human_review`, `fraud_review`).
- **`reporting/exporter.py`**: Generates French/English template draft letter (`build_draft_letter`) and JSON exporters.
- **`orchestration/pipeline.py` & `cli.py`**: Fixed-order orchestrator with `time.perf_counter()` stage timings, non-silent `PipelineError` capture, and `argparse` CLI (`run`, `run-all`, `run-sample`; exit codes `0`, `2`, `3`).

## Blind-Arbitrator Boundary & Access Restrictions

| Module | Allowed Inputs | Explicitly Forbidden Access | Verified By |
|---|---|---|---|
| `src/vericlaim/` (all modules) | Claim inputs, policy contract, `contracts/evidence-store.schema.json` | `expected-results.json`, `expected.json`, `expected-evidence-store.json` | `tests/test_isolation.py` |
| `decision/arbitrator.py` (`arbitrate`) | `EvidenceStore`, `list[PolicyClause]`, `PolicyFacts`, `ConsistencyReport`, `FraudAssessment`, `VeriClaimConfig` | `Path`, `bytes`, `str` file paths, raw attachments, filesystem I/O | `tests/test_isolation.py`, `tests/test_decisions.py::test_blind_arbitrator_succeeds_with_zero_filesystem_access` |
| `fraud/` (`signals.py`, `scorer.py`) | `list[EvidenceItem]`, `ConsistencyReport`, `VeriClaimConfig` | Coverage eligibility rules, expected labels, missing-doc fraud penalties | `tests/test_fraud.py` |
| `extractors/image_extractor.py` | Validated image `AttachmentDescriptor` | Inferring incident date, cause, fault, cost, or fraud; EXIF damage claims | `docs/image_limitations.md`, `tests/test_image_extraction.py` |

## Canonical Error States (`src/vericlaim/errors.py`)

`invalid_input`, `missing_attachment`, `unsupported_type`, `low_quality`, `extraction_failed`, `schema_invalid`, `citation_invalid`, `needs_human_review`.
