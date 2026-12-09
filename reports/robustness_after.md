# Robustness After-Fix Report

- **Total probes:** `49`
- **Overall counts:** `CORRECT=48`, `SAFE_ABSTAIN=1`, `CONFIDENTLY_WRONG=0`

## BEFORE vs AFTER by Probe Group

| Group | Before (C / A / W) | After (C / A / W) |
|---|---|---|
| A_estimate_txt | 16 / 15 / 2 | 32 / 1 / 0 |
| B_pdf | 4 / 0 / 0 | 4 / 0 / 0 |
| C_zone | 2 / 0 / 3 | 5 / 0 / 0 |
| D_claim_json | 4 / 3 / 0 | 7 / 0 / 0 |
| **TOTAL** | **26 / 18 / 5** | **48 / 1 / 0** |

## CONFIDENTLY_WRONG Probes

None.

## Remaining SAFE_ABSTAIN Probes

- **A32** (A_estimate_txt): Amount missing/abstained (status=low_quality); expected 1850.0.; Date missing/abstained; expected '2026-11-18'.
