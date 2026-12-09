# VeriClaim Experiments & Verification Log

Chronological log of real commands and measured outputs executed on `2026-12-09` in `HackShield-Graduate-Hackathon-2026-Data-AI-Challenge` (`Python 3.11.6`, `Windows-10-10.0.19045-SP0`).

| Date | Command | Source Output File | Observed Result |
|---|---|---|---|
| 2026-12-09 | `.\.venv\Scripts\pip.exe install -e ".[dev]"` & `.\.venv\Scripts\pytest.exe -q` | — | Editable install `vericlaim==0.1.0` (`pydantic==2.14.4`, `jsonschema==4.26.0`, `pillow==11.3.0`, `pymupdf==1.28.2`, `pytest==8.4.2`); `no tests ran in 0.01s`. |
| 2026-12-09 | `.\.venv\Scripts\python.exe -m vericlaim.cli run-sample --output results\example-decision.json` | `results/evidence-stores/CLM-DEMO-001.json` | `CLM-DEMO-001: decision=covered route=automatic eligible=1550.0` (exit `0`). |
| 2026-12-09 | `.\.venv\Scripts\python.exe scripts\run_cases.py` | `results/case-results.json`, `results/example-decision.json` | `CLM-SYN-001..004` all `all_pass=True` (`12.042`, `8.756`, `7.438`, `7.603` ms); `CLM-DEMO-001` produced 13 granular evidences vs 6 in `expected-evidence-store.json`. |
| 2026-12-09 | `.\.venv\Scripts\python.exe scripts\run_perturbations.py` | `results/perturbation-results.json` | 5/5 perturbation scenarios (`missing_attachment`, `corrupt_pdf_and_image`, `altered_incident_date_after_policy`, `removed_estimate_from_syn_001`, `prompt_injection_syn_003`) routed safely to `human_review`/`fraud_review`. |
| 2026-12-09 | `.\.venv\Scripts\python.exe scripts\evaluate.py` | `reports/metrics.json`, `reports/error_analysis.md` | Dev split (`4` cases × `5` runs): decision acc `1.0`, routing acc `1.0`, ev citations `42/42`, clause citations `6/6`, mean latency `5.21 ms` (p95 `7.485 ms`). Eval split (`8` cases × `5` runs): decision acc `1.0`, routing acc `1.0`, ev citations `90/90`, clause citations `13/13`, extraction `7/7` amount & `7/7` date, mean latency `5.119 ms` (p95 `6.905 ms`). Cost: `"local-only, no paid API"`. |
| 2026-12-09 | `.\.venv\Scripts\pytest.exe -q` (after `test_isolation.py` initial catch) | — | Initial run caught `expected-results` in `src/vericlaim/schemas.py` docstring (`2 failed, 72 passed`). After docstring fix & `import pymupdf` update: **`74 passed in 1.19s`**, 0 failed, 0 skipped, 0 warnings. |
| 2026-12-09 | `.\.venv\Scripts\python.exe -m vericlaim.cli run` on `CLM-SYN-001` and `EVAL-001` | `results/cli-syn-001.json`, `results/cli-eval-001.json` | Both returned `status=completed, decision=covered, route=automatic` (exit `0`). |
| 2026-12-09 | `git check-ignore -v results reports docs data/eval-split` | — | Exit `1` (none of the 4 paths are ignored by `.gitignore`). |
