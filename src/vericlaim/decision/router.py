"""Deterministic routing helper for claim decisions."""

from __future__ import annotations

from typing import Literal

from vericlaim.config import VeriClaimConfig
from vericlaim.schemas import ConsistencyReport, FraudAssessment


def determine_route(
    decision_status: Literal["covered", "not_covered", "undetermined"],
    consistency: ConsistencyReport,
    fraud: FraudAssessment,
    config: VeriClaimConfig | None = None,
) -> tuple[Literal["automatic", "human_review", "fraud_review"], bool]:
    """Determine final workflow route and needs_human_review flag."""
    _ = config  # reserved for future threshold overrides
    if decision_status in ("covered", "not_covered"):
        return "automatic", False

    if consistency.status == "inconsistent" and fraud.risk_band == "high":
        return "fraud_review", True

    if fraud.risk_band == "high":
        return "fraud_review", True

    return "human_review", True
