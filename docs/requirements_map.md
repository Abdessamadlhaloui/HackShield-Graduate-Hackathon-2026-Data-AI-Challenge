# VeriClaim — Official Requirements & Traceability Map

**Repository:** `HackShield-Graduate-Hackathon-2026-Data-AI-Challenge` (`BRANCH_OfflineMinds`)  
**Scope:** Consolidated requirements extracted strictly from inspected starter documents, schemas, datasets, and `Sinistres_Fraude_VeriClaim_Fiche_Projet_Hackathon 1 1.docx`.  
**Legend for Categories (shown in Notes):**
- `[Explicit Organizer Requirement]` — Functional behavior explicitly requested by the hackathon organizers.
- `[Mandatory Technical Constraint]` — Non-negotiable architectural, safety, or data-integrity rule.
- `[Submission Requirement]` — Concrete artifact, output format, or deliverable required at submission.
- `[Evaluation Requirement]` — Test scenario, perturbation, or quantitative metric used by evaluators.
- `[Optional Recommendation]` — Suggested stack, dataset, or stretch feature (not required for MVP).

> **Note:** Team-proposed engineering decisions are kept in a dedicated section at the end and are **never** presented as official organizer requirements.

---

## Requirements Mapping Table

| ID | Requirement | Source | Priority | Expected behavior | Existing implementation | Verification test | Status | Notes |
|---|---|---|---|---|---|---|---|---|
| REQ-001 | Incoming claim dossier reception and structural validation | `README.md`, `BRIEF.md`, `ARCHITECTURE.md`, `DOCX §3` | Critical | Receive an auto claim dossier, validate required fields and attachment existence/types, and emit `invalid_input` on incomplete or unsupported dossiers. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Explicit Organizer Requirement]` Starter fixtures exist in `data/sample-claim/claim.json` and `data/synthetic-dataset/claims.json` with two different JSON structures. |
| REQ-002 | Claim domain classification / orientation | `ARCHITECTURE.md`, `DOCX §3-4`, `DOCX §6`, `contracts/evidence-store.schema.json` | Medium | Classify/route incoming dossier to the appropriate domain pipeline (`auto`, vs multi-domain `auto/habitation/responsabilite/sante` mentioned in DOCX). | NOT IMPLEMENTED | NO TEST FOUND | NEEDS CLARIFICATION | `[Explicit Organizer Requirement]` `DOCX §3-4` mentions zero-shot multi-domain routing, while `DOCX §6` advises auto-only and `contracts/evidence-store.schema.json` locks `domain` to `"auto"`. |
| REQ-003 | Multimodal analysis across at least two modalities | `README.md`, `BRIEF.md`, `EVALUATION.md`, `DOCX §6` | Critical | Analyze and cross-reference at least two distinct modalities (e.g., form + image and/or form + repair document) inside a unified evidence pipeline. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Explicit Organizer Requirement]` Starter fixtures cover form JSON, `.txt` repair estimate, and `.svg` damage images (`data/sample-claim/`). |
| REQ-004 | Structured claim form and policy metadata extraction | `README.md`, `data/sample-claim/claim.json`, `data/sample-claim/expected-evidence-store.json`, `data/synthetic-dataset/policies.json` | High | Extract declared incident date, type/description, claimed amount, and active policy coverage/deductible into `ev-form-*` and `ev-contract-*` items. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Explicit Organizer Requirement]` Must normalize inline `policy` (`sample-claim`) and external `policy_id` lookup (`synthetic-dataset`). |
| REQ-005 | Document / repair estimate extraction | `BRIEF.md`, `ARCHITECTURE.md`, `DOCX §3-4`, `DATASETS.md`, `data/sample-claim/repair-estimate.txt` | Critical | Extract key fields (reference, vehicle, damage zone, total TTC amount, quote date) from `.txt`/`.pdf` repair estimates with `source_ref` pointers. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Explicit Organizer Requirement]` Note: `data/sample-claim/claim.json` tags `repair-estimate.txt` with `"type": "pdf"`. |
| REQ-006 | Vehicle damage image analysis | `BRIEF.md`, `ARCHITECTURE.md`, `DOCX §3-4`, `data/sample-claim/*.svg`, `data/sample-claim/expected-evidence-store.json` | High | Inspect damage images to identify affected vehicle zone, severity, or absence of notable damage into `ev-image-*` items. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Explicit Organizer Requirement]` Starter dataset uses `.svg` vector illustrations; raster photos require optional VehiDE/CarDD or user-supplied images. |
| REQ-007 | Audio claim statement transcription and cross-checking | `BRIEF.md`, `ARCHITECTURE.md`, `DOCX §3-4`, `contracts/evidence-store.schema.json` | Optional | Transcribe customer audio statement and extract structured evidence (`source_type: "audio"`) for cross-modal verification. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Optional Recommendation]` `contracts/evidence-store.schema.json` allows `"audio"`, and `DOCX §7` suggests Whisper, but no audio fixtures exist in the repo. |
| REQ-008 | Deterministic code-driven orchestrator | `ARCHITECTURE.md`, `DOCX §4-5`, `RESULTS_EXPECTATIONS.md` | Critical | Control pipeline stages, parallel specialist execution where possible, retries, and error states deterministically in code; LLMs must not choose mandatory control steps. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Mandatory Technical Constraint]` `DOCX §5` specifies that the graph must always run to completion with explicit per-failure states rather than crashing mid-run. |
| REQ-009 | Central typed `EvidenceStore` validated against JSON schema | `README.md`, `ARCHITECTURE.md`, `contracts/evidence-store.schema.json`, `RESULTS_EXPECTATIONS.md`, `DOCX §3-4` | Critical | Populate and validate `EvidenceStore` (`claim_id`, `domain="auto"`, `evidences[]` with `^ev-[a-z0-9-]+$`, `confidence` in `[0,1]`, `fraud`, `consistency`) before downstream steps. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Mandatory Technical Constraint]` Schema definition exists in `contracts/evidence-store.schema.json`, but no Python model or runtime validator exists. |
| REQ-010 | Policy contract retrieval with clause citations | `README.md`, `BRIEF.md`, `DOCX §3-5`, `data/synthetic-dataset/contracts/auto-policy-synthetic.md` | Critical | Index/parse contract clauses (`C-01`..`C-05`) and retrieve relevant clauses matching the claim facts with exact clause IDs. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Explicit Organizer Requirement]` `DOCX §5,7` suggest hybrid RAG (dense + BM25 + reranker) for complex contracts; starter contract has 5 structured clauses. |
| REQ-011 | Coverage eligibility & deductible calculation | `RESULTS_EXPECTATIONS.md`, `data/synthetic-dataset/policies.json`, `data/synthetic-dataset/contracts/auto-policy-synthetic.md` (`C-01`, `C-02`, `C-05`) | High | Verify incident date falls within `[effective_from, effective_to]`, check covered perils vs exclusions (`mechanical_failure`), and subtract policy deductible from eligible repair amount. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Explicit Organizer Requirement]` `RESULTS_EXPECTATIONS.md` shows `CLM-SYN-001`: `1850 - 300 = 1550 EUR` in `eligible_amount_eur`. |
| REQ-012 | Cross-modal consistency audit | `ARCHITECTURE.md`, `DOCX §3-4`, `contracts/evidence-store.schema.json`, `data/synthetic-dataset/contracts/auto-policy-synthetic.md` (`C-04`) | Critical | Compare dates, amounts, damaged zones, and incident types across modalities; set `consistency.status` (`consistent`, `ambiguous`, `inconsistent`) and list `issues[]`. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Explicit Organizer Requirement]` Must detect e.g. `CLM-SYN-003` quote predating incident (`2026-11-18` vs `2026-11-25`) and amount mismatch (`1850` vs `9800`). |
| REQ-013 | Explainable fraud risk scoring | `README.md`, `BRIEF.md`, `EVALUATOR_GUIDE.md`, `RESULTS_EXPECTATIONS.md`, `DOCX §3-4` | Critical | Compute `fraud.score` in `[0, 1]` accompanied by human-readable `fraud.signals[]` explaining each risk indicator. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Explicit Organizer Requirement]` `EVALUATION.md` assigns 15/100 points to Fraud & Decision quality; `DOCX §4` mentions GBDT + weak LLM signals as an approach. |
| REQ-014 | Decouple fraud risk from coverage denial | `EVALUATOR_GUIDE.md`, `RESULTS_EXPECTATIONS.md`, `data/synthetic-dataset/contracts/auto-policy-synthetic.md` (`C-04`) | Critical | Treat high fraud scores as risk indicators requiring fraud/human review, never as proof of fraud or automatic `not_covered` determination. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Mandatory Technical Constraint]` Explicitly listed as a judge red flag in `EVALUATOR_GUIDE.md`. |
| REQ-015 | Safe handling of missing evidence (`C-03`) | `EVALUATOR_GUIDE.md`, `RESULTS_EXPECTATIONS.md`, `data/synthetic-dataset/contracts/auto-policy-synthetic.md` (`C-03`) | Critical | Never invent conclusions or impute fraud from missing documents alone; route to human review citing `C-03`. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Mandatory Technical Constraint]` Verified via `CLM-SYN-002` (missing repair estimate). |
| REQ-016 | Blind arbitrator isolation from raw attachments | `README.md`, `ARCHITECTURE.md`, `EVALUATOR_GUIDE.md`, `SUBMISSION.md`, `DOCX §3-4` | Critical | Ensure the arbitrator consumes only validated `EvidenceStore` data and retrieved policy clauses, never raw files, bytes, or attachment contents. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Mandatory Technical Constraint]` `ARCHITECTURE.md` & `EVALUATOR_GUIDE.md` require testing that the arbitrator runs when raw attachments are unavailable. |
| REQ-017 | Strict citation existence and grounding validation | `README.md`, `ARCHITECTURE.md`, `EVALUATOR_GUIDE.md`, `RESULTS_EXPECTATIONS.md`, `DOCX §5` | Critical | Verify every cited `evidence_id` exists in `EvidenceStore.evidences`, every cited clause ID exists in the policy contract, and cited evidence supports the conclusion; reject invalid outputs (`citation_invalid`). | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Mandatory Technical Constraint]` `DOCX §5` specifies rejecting and regenerating outputs with nonexistent citations; `RESULTS_EXPECTATIONS.md` requires 0% ungrounded decisions. |
| REQ-018 | Coverage decision and human-review routing | `BRIEF.md`, `RESULTS_EXPECTATIONS.md`, `EVALUATOR_GUIDE.md`, `data/synthetic-dataset/expected-results.json` | Critical | Produce a traceable coverage decision and route (`automatic` vs `human_review` / `fraud_review`) with confidence and explanation. | NOT IMPLEMENTED | NO TEST FOUND | NEEDS CLARIFICATION | `[Explicit Organizer Requirement]` `RESULTS_EXPECTATIONS.md` uses `decision: "covered"` + `route` + `needs_human_review`, whereas `expected-results.json` uses `coverage_decision: "undetermined"` for `human_review`/`fraud_review` cases. |
| REQ-019 | Minimal explicit error states and degraded-mode handling | `README.md`, `ARCHITECTURE.md`, `EVALUATOR_GUIDE.md`, `DOCX §5` | Critical | Represent and handle `invalid_input`, `low_quality`, `extraction_failed`, `citation_invalid`, and `needs_human_review` explicitly without silent crashes or fabricated outputs. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Mandatory Technical Constraint]` Must preserve an observable, usable state even when a specialist fails or a file is unreadable. |
| REQ-020 | Draft settlement / decision letter generation | `README.md`, `BRIEF.md`, `ARCHITECTURE.md`, `DOCX §3-4`, `DOCX §12` | Medium | Generate a draft decision/settlement letter grounded in the arbitrator's validated decision and citations. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Explicit Organizer Requirement]` Mentioned in `README.md` and `ARCHITECTURE.md` flow; phrased as "si possible, un projet de lettre" in `BRIEF.md` and listed in `DOCX §12`. |
| REQ-021 | Common 4-case synthetic benchmark execution (`CLM-SYN-001`..`004`) | `EVALUATOR_GUIDE.md`, `RESULTS_EXPECTATIONS.md`, `data/synthetic-dataset/README.md`, `data/synthetic-dataset/expected-results.json` | Critical | Run the pipeline on `CLM-SYN-001`..`004` and match expected coverage/routing, fraud risk level, and required clause citations. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Evaluation Requirement]` Note minor discrepancy on `CLM-SYN-003` citations (`C-04` in `EVALUATOR_GUIDE.md` vs `["C-01", "C-04"]` in `expected-results.json`). |
| REQ-022 | Perturbation / degraded-input testing | `README.md`, `EVALUATOR_GUIDE.md`, `RESULTS_EXPECTATIONS.md`, `SUBMISSION.md`, `DOCX §5` | Critical | Execute automated and demo tests with perturbed inputs (missing attachment, altered date, unreadable file) and verify explainable error/human-review behavior. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Evaluation Requirement]` Explicitly checked in `EVALUATOR_GUIDE.md` ("Ajouter ensuite un test perturbé") and `SUBMISSION.md` demo step 5. |
| REQ-023 | Structured decision output export (`results/example-decision.json`) | `RESULTS_EXPECTATIONS.md` | High | Generate a decision JSON containing at least claim ID, decision, routing, fraud risk/signals, cited proofs/clauses, confidence, and explanation. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Submission Requirement]` `RESULTS_EXPECTATIONS.md` notes field names may vary if documented, but required concepts must be present. |
| REQ-024 | Decision, routing, and traceability metrics | `EVALUATION.md`, `RESULTS_EXPECTATIONS.md` | High | Measure decision accuracy, automatic vs human-review routing precision, abstention rate, and ungrounded-citation rate (must be 0%). | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Evaluation Requirement]` Supports the 15-point "Rigueur des mesures et de l'évaluation" rubric criterion. |
| REQ-025 | Fraud detection evaluation metrics and error analysis | `EVALUATOR_GUIDE.md`, `RESULTS_EXPECTATIONS.md` | High | Report score distribution, review threshold, false positive/negative examples, and P/R/F1 + confusion matrix when ground-truth labels exist. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Evaluation Requirement]` `EVALUATOR_GUIDE.md` requires discussing false positives and human-in-the-loop for top fraud-scoring band (11–15 pts). |
| REQ-026 | Extraction and evidence-grounding metrics | `RESULTS_EXPECTATIONS.md`, `DOCX §5` | High | Measure extracted field exact match / P-R, existing citation rate (target 100%), supporting citation rate, and schema validation errors / regenerations. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Evaluation Requirement]` Includes per-stage error tracking as noted in `EVALUATOR_GUIDE.md`. |
| REQ-027 | Operational metrics (latency, failure rate, estimated cost) | `README.md`, `RESULTS_EXPECTATIONS.md`, `SUBMISSION.md` | High | Measure mean and p95 latency per dossier, failure rate per agent, estimated API/compute cost per dossier, and behavior when image/doc/model is unavailable. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Evaluation Requirement]` Required both in `RESULTS_EXPECTATIONS.md` and `SUBMISSION.md` checklist. |
| REQ-028 | Separate held-out evaluation split (anti-leakage / anti-overfitting) | `EVALUATOR_GUIDE.md`, `RESULTS_EXPECTATIONS.md`, `data/synthetic-dataset/README.md`, `DOCX §5` | High | Evaluate final metrics on cases not used to tune prompts or rules (do not report only the 4 dev cases as generalization performance). | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Evaluation Requirement]` `DOCX §5` mentions a protected 200-case reference set for organizer evaluation, which is not present in this repository. |
| REQ-029 | Reproducible local installation and demo execution | `README.md`, `EVALUATOR_GUIDE.md`, `SUBMISSION.md`, `DOCX §10` | Critical | Provide clear install/run instructions and an executable prototype running end-to-end on `data/sample-claim/` and `data/synthetic-dataset/`. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Submission Requirement]` Must run locally even without cloud services (`README.md`, `ARCHITECTURE.md`). |
| REQ-030 | `EvidenceStore` contract / schema deliverable | `SUBMISSION.md`, `RESULTS_EXPECTATIONS.md`, `contracts/evidence-store.schema.json` | Critical | Provide an explicit JSON Schema or Pydantic contract defining `EvidenceStore`. | `contracts/evidence-store.schema.json` | NO TEST FOUND | IMPLEMENTED | `[Submission Requirement]` Starter JSON Schema artifact is provided; runtime Pydantic mirror and automated schema tests are still needed (covered by REQ-009). |
| REQ-031 | Submission documentation, checklist, and 5–8 min presentation | `SUBMISSION.md`, `EVALUATION.md`, `EVALUATOR_GUIDE.md`, `DOCX §10-11` | High | Complete `SUBMISSION.md` checklist, document limits/cost/latency/risks and deterministic vs probabilistic boundaries, and prepare 5-step demo + defense Q&A. | PARTIALLY IMPLEMENTED (`SUBMISSION.md` template unchecked) | NO TEST FOUND | NOT IMPLEMENTED | `[Submission Requirement]` Template exists in `SUBMISSION.md` with all 10 checkboxes currently `[ ]`. |
| REQ-032 | Zero PII/secrets in Git, `.env` hygiene, and dataset license compliance | `README.md`, `DATASETS.md`, `SUBMISSION.md`, `EVALUATOR_GUIDE.md`, `.gitignore`, `.env.example` | Critical | Keep all real PII, credentials, API keys, and raw external datasets out of Git; verify and cite external dataset licenses. | PARTIALLY IMPLEMENTED (`.gitignore`, `.env.example`) | NO TEST FOUND | PARTIALLY IMPLEMENTED | `[Mandatory Technical Constraint]` `.env` is ignored, and starter files contain no confirmed secrets, but `.gitignore` lacks `.venv/`, `data/vehide/*`, keys/DBs, and automated secret/PII checks do not exist. |
| REQ-033 | Git branch & repository submission workflow | `COLLABORATION.md`, `EVALUATOR_GUIDE.md` | High | Submit code on the team's designated branch with documented launch instructions. | NOT IMPLEMENTED (no team code committed yet; local branch `BRANCH_OfflineMinds` set up) | NO TEST FOUND | NEEDS CLARIFICATION | `[Submission Requirement]` `COLLABORATION.md` describes pushing `team-01` directly to `BendaoudHamza/Hackathon_src`, whereas team setup uses fork `Abdessamadlhaloui/...` on `BRANCH_OfflineMinds` with `upstream` `BendaoudHamza/...`. |
| REQ-034 | Optional external image datasets (VehiDE / CarDD) | `README.md`, `DATASETS.md`, `data/vehide/README.md`, `DOCX §7` | Optional | Download VehiDE (~2.35 GB, Apache 2.0) or CarDD locally for damage vision training/testing without committing images to Git. | `data/vehide/README.md` (instructions only) | NO TEST FOUND | NOT IMPLEMENTED | `[Optional Recommendation]` `DATASETS.md` calls CarDD "recommandé" / "meilleure source" while `README.md` and `data/vehide/README.md` select VehiDE as primary; `sample-claim` works without either. |
| REQ-035 | Optional cloud/AI stack & UI portals (LLM, Supabase, Langfuse, Next.js) | `README.md`, `BRIEF.md`, `ARCHITECTURE.md`, `.env.example`, `DOCX §6-7` | Optional | Optionally integrate LiteLLM/local LLM, Hugging Face models, Supabase, Langfuse, FastAPI, and Next.js client/agent portals for Advanced tier. | `.env.example` (env placeholders only) | NO TEST FOUND | NOT IMPLEMENTED | `[Optional Recommendation]` `README.md` and `ARCHITECTURE.md` explicitly confirm a local, cloud-free implementation is acceptable if reproducible. |
| REQ-036 | Advanced stretch capabilities (chat agent, similar-case search, adversarial probes) | `DOCX §12` | Optional | Conversational dossier Q&A, vector similarity search for past claims, indemnification estimation, PDF injection & out-of-domain / fairness probes. | NOT IMPLEMENTED | NO TEST FOUND | NOT IMPLEMENTED | `[Optional Recommendation]` Explicitly listed under "Pour aller plus loin" in the project DOCX; out of scope for core MVP unless time remains. |

---

## 1. Requirement Coverage Summary

- **Total official requirements mapped:** **36** (`REQ-001` through `REQ-036`)
  - Explicit Organizer Requirements: 13 (`REQ-001`–`006`, `REQ-010`–`013`, `REQ-018`, `REQ-020` plus `REQ-002` needing clarification)
  - Mandatory Technical Constraints: 8 (`REQ-008`, `REQ-009`, `REQ-014`–`017`, `REQ-019`, `REQ-032`)
  - Submission Requirements: 5 (`REQ-023`, `REQ-029`, `REQ-030`, `REQ-031`, `REQ-033`)
  - Evaluation Requirements: 6 (`REQ-021`, `REQ-022`, `REQ-024`–`028`)
  - Optional Recommendations: 4 (`REQ-007`, `REQ-034`, `REQ-035`, `REQ-036`)
- **Counts by Status:**
  - `IMPLEMENTED`: **1** (`REQ-030` — JSON schema artifact `contracts/evidence-store.schema.json` exists)
  - `PARTIALLY IMPLEMENTED`: **1** (`REQ-032` — `.gitignore` and `.env.example` exist, but `.gitignore` is incomplete and no automated checks exist)
  - `NOT IMPLEMENTED`: **31** (`REQ-001`, `REQ-003`–`017`, `REQ-019`–`029`, `REQ-031`, `REQ-034`–`036`)
  - `NEEDS CLARIFICATION`: **3** (`REQ-002`, `REQ-018`, `REQ-033`)
  - `UNVERIFIED`: **0** (all starter documents, including the organizer `.docx`, were inspected)

---

## 2. Critical Missing Requirements

All runtime code is currently missing. The highest-severity unimplemented requirements are:
1. **Input normalization & validation (`REQ-001`, `REQ-004`):** Unified ingestion for `sample-claim` and `synthetic-dataset` schemas.
2. **Multimodal extractors (`REQ-003`, `REQ-005`, `REQ-006`):** Form, repair estimate (`.txt`/`.pdf`), and damage image (`.svg`/raster) specialists.
3. **Deterministic orchestrator & error state machine (`REQ-008`, `REQ-019`):** Code-controlled workflow with explicit degraded states (`invalid_input`, `low_quality`, `extraction_failed`, `citation_invalid`, `needs_human_review`).
4. **Runtime `EvidenceStore` contract enforcement (`REQ-009`):** Pydantic models and `jsonschema` validation against `contracts/evidence-store.schema.json`.
5. **Policy retrieval, consistency audit, and explainable fraud scorer (`REQ-010`, `REQ-011`, `REQ-012`, `REQ-013`, `REQ-014`, `REQ-015`):** Deterministic cross-checking without conflating missing evidence or fraud scores with coverage denial.
6. **Blind arbitrator & strict citation gate (`REQ-016`, `REQ-017`):** Isolated arbitration accepting only `EvidenceStore` + retrieved clauses, rejecting any nonexistent `ev-*` or `C-*` citation.
7. **Evaluation benchmark & perturbation execution (`REQ-021`, `REQ-022`, `REQ-023`, `REQ-029`):** End-to-end execution on `CLM-SYN-001`..`004`, perturbed cases, and `results/example-decision.json`.

---

## 3. Missing Verification Tests

**0 automated tests exist** (`NO TEST FOUND` across all 36 requirements). The following test suites must be built:
- **Schema & contract tests:** Validate `contracts/evidence-store.schema.json` against `data/sample-claim/expected-evidence-store.json` and negative cases (bad `evidence_id`, out-of-range `confidence`, invalid enums).
- **Ingestion & normalization tests:** Test `CLM-DEMO-001`, `CLM-SYN-001`..`004`, missing files, corrupt JSON, and path traversal rejection.
- **Specialist extractor tests:** Deterministic extraction assertions on `repair-estimate.txt` and `damage-*.svg`, plus empty/corrupt attachment handling (`low_quality` / `extraction_failed`).
- **Consistency & fraud tests:** Verify `CLM-SYN-002` missing estimate adds `0` fraud penalty (`C-03`), and `CLM-SYN-003` catches date/amount contradictions (`C-04`).
- **Blind arbitrator & citation firewall tests:**
  - Verify arbitrator runs cleanly when raw attachment files are unavailable/deleted (`REQ-016`).
  - Verify fabricated `ev-*` or `C-*` citations are rejected with `citation_invalid` (`REQ-017`).
- **End-to-end & perturbation tests:** Automated pytest coverage of `CLM-SYN-001`..`004`, `CLM-DEMO-001`, missing/corrupt/altered-date perturbations (`REQ-021`, `REQ-022`), and an independent held-out synthetic split (`REQ-028`).

---

## 4. Contradictions Between Official Documents

1. **Decision outcome vocabulary (`REQ-018`):**
   - `RESULTS_EXPECTATIONS.md` (`example-decision.json`) uses `"decision": "covered"` + `"route": "automatic"` + `"needs_human_review": false` (and project constraints require final coverage outcomes `covered`, `not_covered`, `human_review`).
   - `data/synthetic-dataset/expected-results.json` uses `"coverage_decision": "undetermined"` with `"route": "human_review"` (`CLM-SYN-002`) and `"route": "fraud_review"` (`CLM-SYN-003`).
2. **Required citations for `CLM-SYN-003` (`REQ-021`):**
   - `EVALUATOR_GUIDE.md` states: `"Signaler les contradictions et transmettre en revue fraude, citer C-04"`.
   - `data/synthetic-dataset/expected-results.json` specifies `"required_citations": ["C-01", "C-04"]`.
3. **Domain scope (`REQ-002`):**
   - `DOCX §3-4` describes zero-shot domain classification across `auto`, `habitation`, `responsabilité`, `santé` (`facebook/bart-large-mnli`).
   - `DOCX §6` narrows the hackathon scope to automobile claims, and `contracts/evidence-store.schema.json` enforces `"domain": { "enum": ["auto"] }`.
4. **Input claim JSON schemas (`REQ-001`, `REQ-004`):**
   - `data/sample-claim/claim.json` includes `domain`, `declared_at`, embedded `policy`, and object attachments `[{"type": "pdf", "path": "repair-estimate.txt"}]` (`.txt` labeled `"pdf"`).
   - `data/synthetic-dataset/claims.json` uses top-level `policy_id`, `estimated_amount_eur`, `reported_by`, and string-list relative `attachments`.
5. **Git repository & branch workflow (`REQ-033`):**
   - `COLLABORATION.md` instructs cloning `BendaoudHamza/Hackathon_src.git` and pushing `team-01` directly to the central repository.
   - OfflineMinds' actual setup uses fork `origin = Abdessamadlhaloui/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge.git` on `BRANCH_OfflineMinds` and `upstream = BendaoudHamza/...`.
6. **Recommended primary vision dataset (`REQ-034`):**
   - `DATASETS.md` calls CarDD `"recommandé pour ce hackathon"` and `"la meilleure source"`, while highlighting VehiDE as `"Dataset principal retenu"`. `README.md` and `data/vehide/README.md` designate VehiDE as the primary dataset.

---

## 5. Unresolved Questions

1. **Decision output contract:** Should `ClaimDecision.decision` strictly emit `{covered, not_covered, human_review}` while also exposing `route` (`automatic` | `human_review` | `fraud_review`) so both `RESULTS_EXPECTATIONS.md` and `expected-results.json` align cleanly?
2. **`CLM-SYN-003` citation target:** Should `CLM-SYN-003` cite `["C-01", "C-04"]` (satisfying both `expected-results.json` and `EVALUATOR_GUIDE.md`)?
3. **LLM / Vision / UI scope:** Should the MVP remain 100% deterministic offline Python + CLI/JSON first, and which optional enhancements (LiteLLM via `.env`, FastAPI endpoint, Next.js review portal, or local VehiDE subset) are desired afterward?
4. **Audio modality (`REQ-007`):** Should audio transcription be deferred unless time permits after the auto form + document + image pipeline passes all evaluations?

---

## 6. Recommended Implementation Order

*(All file paths below are **proposed** files to be created during implementation, not existing files.)*

1. **Repo & package setup (`REQ-032`, `REQ-029`):** Harden `.gitignore` (`.venv/`, `data/vehide/*`, keys/DBs, model weights) and create `Proposed: pyproject.toml`, `Proposed: src/vericlaim/config.py`, `Proposed: tests/`.
2. **Typed contracts & schema validation (`REQ-009`, `REQ-019`):** Create `Proposed: src/vericlaim/schemas.py` and `Proposed: src/vericlaim/errors.py` validated directly against existing `contracts/evidence-store.schema.json`.
3. **Unified ingestion & modality classifier (`REQ-001`, `REQ-002`, `REQ-004`):** Create `Proposed: src/vericlaim/ingestion.py` normalizing both `data/sample-claim/claim.json` and `data/synthetic-dataset/claims.json` + `policies.json`.
4. **Specialist extractors (`REQ-003`, `REQ-005`, `REQ-006`):** Create `Proposed: src/vericlaim/extractors/{form_extractor.py,document_extractor.py,image_extractor.py}` for deterministic form, `.txt`/`.pdf`, and `.svg`/raster extraction.
5. **Policy parser & retrieval (`REQ-010`, `REQ-011`):** Create `Proposed: src/vericlaim/policy.py` parsing `data/synthetic-dataset/contracts/auto-policy-synthetic.md` (`C-01`..`C-05`) and checking policy dates/coverages/deductibles.
6. **Consistency audit & explainable fraud scorer (`REQ-012`, `REQ-013`, `REQ-014`, `REQ-015`):** Create `Proposed: src/vericlaim/consistency.py` and `Proposed: src/vericlaim/fraud.py`.
7. **Blind arbitrator, citation validator & letter writer (`REQ-016`, `REQ-017`, `REQ-018`, `REQ-020`):** Create `Proposed: src/vericlaim/{evidence_store.py,citations.py,arbitrator.py,letter.py}`.
8. **Deterministic orchestrator & CLI (`REQ-008`, `REQ-023`, `REQ-029`):** Create `Proposed: src/vericlaim/{orchestrator.py,cli.py}` and generate `Proposed: results/example-decision.json`.
9. **Test & perturbation suite (`REQ-021`, `REQ-022`, `REQ-024`–`028`):** Create `Proposed: tests/test_*.py`, `Proposed: data/eval-split/`, and `Proposed: scripts/evaluate.py`.
10. **Documentation & optional extensions (`REQ-031`, `REQ-034`, `REQ-035`):** Complete `SUBMISSION.md` & `README.md`, then optionally add FastAPI / LLM adapter / VehiDE evaluation if time permits.

---

## Team-Proposed Engineering Decisions (Not Official Requirements)

The following choices are proposed by the engineering team to satisfy official requirements reliably within hackathon constraints:
- **Deterministic-first Python core:** Use Python 3.10+, Pydantic v2, `jsonschema`, and `pytest` as the offline-capable core so every control gate, citation check, and baseline evaluation runs reproducibly without paid APIs or network access.
- **Optional LLM / Vision adapters:** Keep LiteLLM (`LLM_API_KEY`) and raster/VehiDE vision models behind explicit optional interfaces with schema validation and deterministic fallbacks rather than hard runtime dependencies.
- **Dual-field decision compatibility:** Emit `decision` strictly in `{"covered", "not_covered", "human_review"}` while also including `route` (`"automatic" | "human_review" | "fraud_review"`) and `needs_human_review` so both architectural rules and `RESULTS_EXPECTATIONS.md` / `expected-results.json` work seamlessly.
- **Minimal-dependency local retrieval:** Use structured clause parsing + deterministic keyword/rule matching on `auto-policy-synthetic.md` for MVP reliability, adding `rank_bm25`/dense retrieval only if larger unstructured policy corpora are introduced.
