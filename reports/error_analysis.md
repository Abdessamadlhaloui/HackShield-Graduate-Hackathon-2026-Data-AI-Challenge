# VeriClaim Error Analysis

- **Git commit:** `de364093360ccab09b8d05700a591e110ac9e3f9`
- **Dev split (`CLM-SYN-001`..`004`):** decision accuracy = `0.75`, routing accuracy = `0.5`
- **Eval split (`EVAL-001`..`008`, team-authored synthetic):** decision accuracy = `1.0`, routing accuracy = `1.0`

## Mismatches

- **[dev_split] CLM-SYN-001**: expected `covered`/`automatic` (clauses `['C-01', 'C-05']`), got `undetermined`/`human_review` (clauses `['C-03']`). Cause: Automated decision withheld (consistency=ambiguous, fraud_band=unknown). Routed to human_review citing evidences ['ev-form-incident-date', 'ev-form-incident-type', 'ev-form-estimated-amount', 'ev-contract-policy-coverage', 'ev-contract-policy-deductible', 'ev-contract-policy-dates', 'ev-pdf-estimate-date', 'ev-image-left-side'] and clauses ['C-03'].
- **[dev_split] CLM-SYN-003**: expected `undetermined`/`fraud_review` (clauses `['C-01', 'C-04']`), got `undetermined`/`human_review` (clauses `['C-01', 'C-04']`). Cause: Automated decision withheld (consistency=inconsistent, fraud_band=review). Routed to human_review citing evidences ['ev-form-incident-date', 'ev-form-incident-type', 'ev-form-estimated-amount', 'ev-contract-policy-coverage', 'ev-contract-policy-deductible', 'ev-contract-policy-dates', 'ev-pdf-estimate-date', 'ev-image-left-side'] and clauses ['C-01', 'C-04'].

## Scope & Limitations

- `data/eval-split/` consists of team-authored synthetic cases created after rule development, not an independent real-world benchmark.
- Fraud precision/recall/F1 and calibration are not measured.
