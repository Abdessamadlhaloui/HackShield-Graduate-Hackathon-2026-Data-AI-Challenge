# VeriClaim Error Analysis

- **Git commit:** `0209b9e4236378977a51bbbd55dc120bc129a570`
- **Dev split (`CLM-SYN-001`..`004`):** decision accuracy = `1.0`, routing accuracy = `1.0`
- **Eval split (`EVAL-001`..`008`, team-authored synthetic):** decision accuracy = `1.0`, routing accuracy = `1.0`

## Mismatches

No mismatches observed across the 4 dev cases or 8 team-authored eval cases.

## Scope & Limitations

- `data/eval-split/` consists of team-authored synthetic cases created after rule development, not an independent real-world benchmark.
- Fraud precision/recall/F1 and calibration are not measured.
