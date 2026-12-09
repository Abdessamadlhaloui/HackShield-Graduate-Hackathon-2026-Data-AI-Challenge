"""Rule-based heuristic fraud risk scorer (not a calibrated probability)."""

from __future__ import annotations

from vericlaim.config import VeriClaimConfig
from vericlaim.fraud.signals import evaluate_fraud_signals
from vericlaim.schemas import ConsistencyReport, EvidenceItem, FraudAssessment


def score_fraud_risk(
    evidences: list[EvidenceItem],
    consistency: ConsistencyReport,
    config: VeriClaimConfig | None = None,
) -> FraudAssessment:
    """Aggregate named heuristic fraud signals into a bounded score in [0, 1].

    - R = min(1.0, sum(w_i * s_i))
    - Missing mandatory evidence sets risk_band='unknown' (when no high-risk contradiction
      triggers 'high') and NEVER increases the fraud score.
    - Always labeled score_type='heuristic_not_calibrated_probability'.
    """
    cfg = config or VeriClaimConfig()
    signals = evaluate_fraud_signals(evidences, consistency, config=cfg)

    raw_sum = sum(sig.weight * sig.strength for sig in signals)
    score = round(min(1.0, max(0.0, raw_sum)), 4)

    if score >= cfg.fraud_threshold_high:
        risk_band = "high"
    elif consistency.missing_mandatory_evidence and score < cfg.fraud_threshold_low:
        risk_band = "unknown"
    elif score >= cfg.fraud_threshold_low:
        risk_band = "review"
    else:
        risk_band = "low"

    signal_messages = [
        f"[{sig.signal_id}] (w={sig.weight:.2f}, s={sig.strength:.2f}, sev={sig.severity}) {sig.reason}"
        for sig in signals
    ]

    return FraudAssessment(
        score=score,
        risk_band=risk_band,  # type: ignore[arg-type]
        score_type="heuristic_not_calibrated_probability",
        signals=signals,
        signal_messages=signal_messages,
        weights_used=dict(cfg.fraud_weights),
    )
