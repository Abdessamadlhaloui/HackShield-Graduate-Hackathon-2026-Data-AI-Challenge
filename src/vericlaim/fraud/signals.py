"""Named deterministic fraud risk signals derived from EvidenceStore & ConsistencyReport."""

from __future__ import annotations

from vericlaim.config import VeriClaimConfig
from vericlaim.schemas import ConsistencyReport, EvidenceItem, FraudSignal


def _make_signal(
    signal_id: str,
    strength: float,
    weight: float,
    severity: str,
    evidence_ids: list[str],
    reason: str,
    false_positive_risk: str,
) -> FraudSignal:
    clamped_s = max(0.0, min(1.0, float(strength)))
    clamped_w = max(0.0, min(1.0, float(weight)))
    contribution = round(clamped_s * clamped_w, 4)
    return FraudSignal(
        signal_id=signal_id,
        strength=round(clamped_s, 4),
        weight=round(clamped_w, 4),
        contribution=contribution,
        severity=severity,  # type: ignore[arg-type]
        evidence_ids=list(dict.fromkeys(evidence_ids)),
        reason=reason,
        false_positive_risk=false_positive_risk,
    )


def evaluate_fraud_signals(
    evidences: list[EvidenceItem],
    consistency: ConsistencyReport,
    config: VeriClaimConfig | None = None,
) -> list[FraudSignal]:
    """Compute named heuristic fraud signals without using expected labels or coverage rules.

    Missing documents alone NEVER produce a fraud signal.
    """
    cfg = config or VeriClaimConfig()
    weights = cfg.fraud_weights
    signals: list[FraudSignal] = []

    for issue in consistency.issues:
        if issue.issue_id == "amount-mismatch" and issue.kind == "material_contradiction":
            rel_diff = float(issue.values.get("relative_diff", 0.0))
            strength = 1.0 if rel_diff >= cfg.amount_major_mismatch_ratio else min(1.0, rel_diff / cfg.amount_major_mismatch_ratio)
            signals.append(
                _make_signal(
                    signal_id="cross_document_amount_mismatch",
                    strength=strength,
                    weight=weights.get("cross_document_amount_mismatch", 0.37),
                    severity="high" if strength >= 0.8 else "medium",
                    evidence_ids=issue.evidence_ids,
                    reason=issue.message,
                    false_positive_risk="Legitimate supplemental repair estimates or preliminary rough user guesses may differ from final garage quotes.",
                )
            )
        elif issue.issue_id == "estimate-predates-incident" and issue.kind == "material_contradiction":
            signals.append(
                _make_signal(
                    signal_id="estimate_predates_incident",
                    strength=1.0,
                    weight=weights.get("estimate_predates_incident", 0.38),
                    severity="high",
                    evidence_ids=issue.evidence_ids,
                    reason=issue.message,
                    false_positive_risk="Typographical date error by claimant or garage (e.g., wrong month/day).",
                )
            )
        elif issue.issue_id == "damage-zone-mismatch" and issue.kind == "material_contradiction":
            signals.append(
                _make_signal(
                    signal_id="damage_description_mismatch",
                    strength=1.0,
                    weight=weights.get("damage_description_mismatch", 0.10),
                    severity="medium",
                    evidence_ids=issue.evidence_ids,
                    reason=issue.message,
                    false_positive_risk="Partial camera angles or multi-panel impacts may omit a damaged area.",
                )
            )
        elif issue.issue_id == "incident-outside-policy-dates" and issue.kind == "material_contradiction":
            signals.append(
                _make_signal(
                    signal_id="policy_date_anomaly",
                    strength=1.0,
                    weight=weights.get("policy_date_anomaly", 0.10),
                    severity="medium",
                    evidence_ids=issue.evidence_ids,
                    reason=issue.message,
                    false_positive_risk="Policy renewal/endorsement lag or claimant date-entry mistake.",
                )
            )
        elif issue.issue_id.startswith("duplicate-attachment-"):
            signals.append(
                _make_signal(
                    signal_id="duplicate_attachment",
                    strength=1.0,
                    weight=weights.get("duplicate_attachment", 0.05),
                    severity="low",
                    evidence_ids=issue.evidence_ids,
                    reason=issue.message,
                    false_positive_risk="Claimant accidentally uploaded the same file twice.",
                )
            )

    return signals
