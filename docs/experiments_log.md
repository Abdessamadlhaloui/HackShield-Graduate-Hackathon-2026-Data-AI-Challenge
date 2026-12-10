# VeriClaim Experiments & Verification Log

Chronological log of real commands and measured outputs executed on `2026-12-09` in `HackShield-Graduate-Hackathon-2026-Data-AI-Challenge` (`Python 3.11.6`, `Windows-10-10.0.19045-SP0`, `AMD64`, `8` CPUs).

| Date | Task | Command | Source Output File | Observed Result |
|---|---|---|---|---|
| 2026-12-09 | Setup | `.\.venv\Scripts\pip.exe install -e ".[dev]"` | — | Installed `vericlaim==0.1.0`, `pydantic==2.14.4`, `jsonschema==4.26.0`, `pillow==11.3.0`, `pymupdf==1.28.2`, `pytest==8.4.2`. |
| 2026-12-09 | T11–T14 | `scripts\run_cases.py`, `scripts\run_perturbations.py` | `results/case-results.json`, `results/perturbation-results.json` | `CLM-SYN-001..004` all `all_pass=True`; `5/5` perturbations routed safely to `human_review`/`fraud_review`. |
| 2026-12-09 | T14b | `.\.venv\Scripts\pytest.exe -q` | — | Replaced `fitz` with `pymupdf` and fixed `schemas.py` docstring -> `74 passed in 1.19s`, `0` warnings. |
| 2026-12-09 | T16–T17 | `scripts\build_report.py` | `reports/OfflineMinds_Report.pdf` | Compiled 6-page PDF (`217,755` bytes) via MiKTeX `pdflatex`. |
| 2026-12-09 | **F1 (Before)** | `.\.venv\Scripts\python.exe scripts\run_robustness.py` & `pytest -q` | `results/robustness-baseline.json`, `reports/robustness_baseline.md` | `49` probes: `CORRECT=26`, `SAFE_ABSTAIN=18`, `CONFIDENTLY_WRONG=5` (`A26`, `A27`, `C02`, `C03`, `C04`). `pytest`: `118 passed, 5 xfailed`. |
| 2026-12-09 | **F2 (Intermediate)** | `.\.venv\Scripts\python.exe scripts\run_robustness.py after` | — | Caught `A30` (`\s*` crossing newline onto `Date du devis: 2026-11-18`) and CRLF `$` mismatch on `A32` / `repair-estimate.txt`; fixed both in `document_extractor.py`. |
| 2026-12-09 | **F2 (After)** | `.\.venv\Scripts\python.exe scripts\run_robustness.py after` & `pytest -q` | `results/robustness-after.json`, `reports/robustness_after.md` | `49` probes: **`CORRECT=49`, `SAFE_ABSTAIN=0`, `CONFIDENTLY_WRONG=0`**. `pytest`: `123 passed in 1.41s`. |
| 2026-12-09 | **F3 (Before -> After)** | `.\.venv\Scripts\pytest.exe -q` & `scripts\benchmark_scale.py` | — | Before: `2 failed, 125 passed` (heading variants & accented/unknown coverage). After fix: **`127 passed in 1.93s`**. 200-claim scale: `mean=6.653 ms`, `median=6.295 ms`, `p95=10.222 ms`, `slowdown_ratio=0.692`. |
| 2026-12-09 | **F4** | `.\.venv\Scripts\python.exe scripts\evaluate.py` & `pytest -q` | `reports/metrics.json`, `reports/error_analysis.md` | Dev (`4`): `1.0` acc, `42/42` ev, `6/6` cl, mean `6.365 ms` (p95 `10.374 ms`). Eval (`8`): `1.0` acc, `90/90` ev, `13/13` cl, `7/7` amt/date, mean `6.138 ms` (p95 `8.926 ms`). Robustness (`49`): `49/0/0`. Scale (`200`): mean `6.05 ms`, median `6.075 ms`, p95 `9.143 ms`. `pytest`: **`127 passed in 1.60s`**. |
