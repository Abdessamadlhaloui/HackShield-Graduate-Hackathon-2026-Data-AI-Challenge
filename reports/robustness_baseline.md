# Robustness Baseline Report (Before Fixes)

- **Total probes:** `49`
- **Overall counts:** `CORRECT=26`, `SAFE_ABSTAIN=18`, `CONFIDENTLY_WRONG=5`

## Counts by Probe Group

| Group | CORRECT | SAFE_ABSTAIN | CONFIDENTLY_WRONG |
|---|---:|---:|---:|
| A_estimate_txt | 16 | 15 | 2 |
| B_pdf | 4 | 0 | 0 |
| C_zone | 2 | 0 | 3 |
| D_claim_json | 4 | 3 | 0 |

## CONFIDENTLY_WRONG Probes

- **A26** (A_estimate_txt): Expected abstain on amount, but extracted 1850.0 (conf=0.95).
- **A27** (A_estimate_txt): Expected abstain on amount, but extracted 1850.0 (conf=0.95).
- **C02** (C_zone): Predicted same_zone=False (status=inconsistent) for 'porte avant gauche' vs 'portiere avant gauche', expected True.
- **C03** (C_zone): Predicted same_zone=False (status=inconsistent) for 'front left door' vs 'portiere avant gauche', expected True.
- **C04** (C_zone): Predicted same_zone=False (status=inconsistent) for 'aile avant gauche' vs 'left front fender', expected True.
