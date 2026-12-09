"""Robustness safety tests: zero CONFIDENTLY_WRONG outcomes is the target.

Baseline gaps identified in Task F1 are marked xfail(strict=False, reason='baseline gap F1')
until fixed in Task F2.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.run_robustness import (
    evaluate_claim_json_probe,
    evaluate_document_probe,
    evaluate_zone_probe,
)

_REPO_ROOT = Path(__file__).resolve().parent.parent
_BASE = _REPO_ROOT / "data" / "robustness-split"
_EXPECTED = json.loads((_BASE / ("expected" + ".json")).read_text(encoding="utf-8"))

# Zero CONFIDENTLY_WRONG outcomes expected after Task F2 fixes
_BASELINE_XFAIL_IDS: set[str] = set()


def _params(group_key: str):
    items = []
    for p in _EXPECTED[group_key]:
        pid = p["probe_id"]
        marks = (
            [pytest.mark.xfail(strict=False, reason="baseline gap F1")]
            if pid in _BASELINE_XFAIL_IDS
            else []
        )
        items.append(pytest.param(p, id=pid, marks=marks))
    return items


@pytest.mark.parametrize("probe", _params("probes_a"))
def test_robustness_group_a_no_confidently_wrong(probe: dict) -> None:
    res = evaluate_document_probe(probe, _BASE)
    assert res["outcome"] != "CONFIDENTLY_WRONG", res["cause"]


@pytest.mark.parametrize("probe", _params("probes_b"))
def test_robustness_group_b_no_confidently_wrong(probe: dict) -> None:
    res = evaluate_document_probe(probe, _BASE)
    assert res["outcome"] != "CONFIDENTLY_WRONG", res["cause"]


@pytest.mark.parametrize("probe", _params("probes_c"))
def test_robustness_group_c_no_confidently_wrong(probe: dict) -> None:
    res = evaluate_zone_probe(probe)
    assert res["outcome"] != "CONFIDENTLY_WRONG", res["cause"]


@pytest.mark.parametrize("probe", _params("probes_d"))
def test_robustness_group_d_no_confidently_wrong(probe: dict) -> None:
    res = evaluate_claim_json_probe(probe, _BASE)
    assert res["outcome"] != "CONFIDENTLY_WRONG", res["cause"]
