# VeriClaim Architecture (`src/vericlaim/`)

All descriptions below reflect the implemented offline deterministic Python 3.11 codebase (F5 optional vision observer was not implemented).

## Pipeline Data Flow (Exact Implemented Order in `orchestration/pipeline.py`)

```mermaid
flowchart TD
    A["1. Load & Validate (ingestion/loader.py, validator.py, classifier.py)"] --> B["2. Form & Policy Extraction (extractors/form_extractor.py)"]
    B --> C["3. Document Extraction .txt/.pdf (extractors/document_extractor.py + normalize.py)"]
    C --> D["4. Image Extraction .svg/raster (extractors/image_extractor.py)"]
    D --> E["5. Policy Retrieval & Facts (policy/clause_loader.py, retriever.py)"]
    E --> F["6. Consistency Audit (reasoning/consistency.py + normalize.py)"]
    F --> G["7. Heuristic Fraud Scorer (fraud/signals.py, scorer.py)"]
    G --> H["8. EvidenceStore Build & Schema Gate (evidence/store.py, validator.py)"]
    H -->|"Validated EvidenceStore + PolicyFacts ONLY"| I["9. Blind Arbitrator (decision/arbitrator.py, router.py, reasoning/coverage.py)"]
    I --> J["10. Citation Validation (evidence/citation_validator.py)"]
    J --> K["11. JSON & Draft Letter Export (reporting/exporter.py, contracts/decision-output.schema.json)"]
```

## Module Responsibilities

- **`config.py`**: Loads optional `.env` via stdlib only (`load_dotenv_stdlib`) and exposes `VeriClaimConfig` constants.
- **`errors.py`**: Defines `ErrorState` enum (`8` codes) and `PipelineError` dataclass.
- **`schemas.py`**: Pydantic v2 contracts (`NormalizedClaim`, `EvidenceStore`, `ClaimDecision`, `PipelineResult`, etc.).
- **`ingestion/` (`loader.py`, `validator.py`, `classifier.py`)**: Dual-layout normalization, path-traversal/symlink-escape blocking, 10 MB cap, SHA-256 duplicates, content sniffing, ISO datetimes with timezone, and EUR string amounts.
- **`extractors/` (`base.py`, `normalize.py`, `form_extractor.py`, `document_extractor.py`, `image_extractor.py`)**:
  - `normalize.py`: Amount/currency parser, European/FR/EN/ambiguous-slash date parser, FR/EN vehicle zone alias normalizer.
  - `document_extractor.py`: CRLF-safe `.txt` regex + `pymupdf` `.pdf` extraction with TTC-over-HT priority, non-EUR currency guard, and conflicting-total separation.
  - `image_extractor.py`: Safe `.svg` XML parsing (`"synthetic SVG parsing (not computer vision)"`) and Pillow raster validation (`observation="uncertain"`, `needs_human_review`).
- **`evidence/` (`validator.py`, `store.py`, `citation_validator.py`)**: Draft 2020-12 `jsonschema` + Pydantic `EvidenceStore` gate (assembled after `consistency` and `fraud`) and strict `ev-*`/`C-*` citation validator.
- **`policy/` (`clause_loader.py`, `retriever.py`)**: Multi-heading `C-XX` parser (raises if empty), accent-folded `COVERAGE_ALIAS_MAP`, unknown-coverage detection, and `PolicyFacts` / clause retrieval.
- **`reasoning/` (`consistency.py`, `coverage.py`)**, **`fraud/` (`signals.py`, `scorer.py`)**, **`decision/` (`arbitrator.py`, `router.py`)**, **`reporting/exporter.py`**, **`orchestration/pipeline.py`**, **`cli.py`**.

## Blind-Arbitrator Boundary & Access Restrictions

| Module | Allowed Inputs | Explicitly Forbidden Access | Verified By |
|---|---|---|---|
| `src/vericlaim/` | Claim inputs, policy contract, `contracts/evidence-store.schema.json` | `expected-results.json`, `expected.json`, `expected-evidence-store.json` | `tests/test_isolation.py` |
| `decision/arbitrator.py` (`arbitrate`) | `EvidenceStore`, `list[PolicyClause]`, `PolicyFacts`, `ConsistencyReport`, `FraudAssessment`, `VeriClaimConfig` | `Path`, `bytes`, `str` file paths, raw attachments, filesystem I/O | `tests/test_isolation.py`, `tests/test_decisions.py` |
| `fraud/` (`signals.py`, `scorer.py`) | `list[EvidenceItem]`, `ConsistencyReport`, `VeriClaimConfig` | Coverage eligibility, expected labels, missing-doc penalties | `tests/test_fraud.py` |
| `extractors/image_extractor.py` | Validated image `AttachmentDescriptor` | Inferring date, cause, fault, cost, or fraud; EXIF damage claims | `docs/image_limitations.md`, `tests/test_image_extraction.py` |
