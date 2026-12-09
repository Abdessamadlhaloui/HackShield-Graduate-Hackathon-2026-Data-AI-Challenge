"""Configuration loader and documented deterministic thresholds for VeriClaim."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def load_dotenv_stdlib(env_path: Path | None = None) -> dict[str, str]:
    """Load key=value pairs from an optional .env file using only Python stdlib.

    Does not crash if the file is absent. Existing environment variables take precedence.
    """
    if env_path is None:
        env_path = Path.cwd() / ".env"

    loaded: dict[str, str] = {}
    if not env_path.is_file():
        return loaded

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            loaded[key] = value
            os.environ.setdefault(key, value)
    return loaded


# Documented team assumptions for heuristic fraud scoring and confidence cutoffs.
# Sum of weights <= 1.0.
# Fraud scores are UNCALIBRATED TEAM ASSUMPTIONS, never calibrated probabilities.
DEFAULT_FRAUD_WEIGHTS: dict[str, float] = {
    "estimate_predates_incident": 0.38,
    "cross_document_amount_mismatch": 0.37,
    "damage_description_mismatch": 0.10,
    "policy_date_anomaly": 0.10,
    "duplicate_attachment": 0.05,
}


@dataclass(frozen=True)
class VeriClaimConfig:
    """Central configuration for thresholds, fraud weights, and confidence cutoffs."""

    # Fraud risk thresholds (team assumptions)
    fraud_threshold_low: float = 0.30
    fraud_threshold_high: float = 0.70
    fraud_weights: dict[str, float] = field(
        default_factory=lambda: dict(DEFAULT_FRAUD_WEIGHTS)
    )

    # Amount mismatch tolerances (team assumptions)
    amount_moderate_mismatch_ratio: float = 0.20
    amount_major_mismatch_ratio: float = 0.50

    # Confidence cutoffs for automated routing
    min_evidence_confidence: float = 0.60
    min_decision_confidence: float = 0.70

    # Optional environment settings (unused in offline deterministic mode)
    llm_model: str = ""

    @classmethod
    def from_env(cls, env_path: Path | None = None) -> VeriClaimConfig:
        """Create configuration after optionally reading a local .env file."""
        load_dotenv_stdlib(env_path)
        return cls(
            llm_model=os.environ.get("LLM_MODEL", ""),
        )
