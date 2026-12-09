"""Deterministic cross-modal consistency auditor for VeriClaim."""

from __future__ import annotations

from datetime import date

from vericlaim.config import VeriClaimConfig
from vericlaim.extractors.normalize import zones_match
from vericlaim.schemas import (
    AttachmentDescriptor,
    ConsistencyIssue,
    ConsistencyReport,
    EvidenceItem,
    PolicyFacts,
)


def _find_first_by_prefix(evidences: list[EvidenceItem], prefix: str) -> EvidenceItem | None:
    for ev in evidences:
        if ev.evidence_id == prefix or ev.evidence_id.startswith(prefix):
            return ev
    return None


def _find_all_by_prefix(evidences: list[EvidenceItem], prefix: str) -> list[EvidenceItem]:
    return [ev for ev in evidences if ev.evidence_id.startswith(prefix)]


def audit_consistency(
    evidences: list[EvidenceItem],
    policy_facts: PolicyFacts,
    attachments: list[AttachmentDescriptor] | None = None,
    config: VeriClaimConfig | None = None,
    amount_tolerance_ratio: float | None = None,
) -> ConsistencyReport:
    """Compare comparable facts across form, document, image, and contract evidence.

    Status mapping:
    - 'inconsistent': at least one 'material_contradiction'
    - 'ambiguous': no material contradiction, but at least one 'missing_evidence' or 'low_confidence'
    - 'consistent': no contradictions, missing evidence, or low-confidence blockers
    """
    cfg = config or VeriClaimConfig()
    tolerance = (
        amount_tolerance_ratio
        if amount_tolerance_ratio is not None
        else cfg.amount_moderate_mismatch_ratio
    )

    issues: list[ConsistencyIssue] = []
    missing_mandatory = False

    form_date_ev = _find_first_by_prefix(evidences, "ev-form-incident-date")
    form_type_ev = _find_first_by_prefix(evidences, "ev-form-incident-type")
    form_amount_ev = _find_first_by_prefix(evidences, "ev-form-estimated-amount")
    policy_dates_ev = _find_first_by_prefix(evidences, "ev-contract-policy-dates")
    policy_cov_ev = _find_first_by_prefix(evidences, "ev-contract-policy-coverage")

    est_amount_ev = _find_first_by_prefix(evidences, "ev-pdf-estimate-amount")
    est_date_ev = _find_first_by_prefix(evidences, "ev-pdf-estimate-date")
    est_zones_ev = _find_first_by_prefix(evidences, "ev-pdf-estimate-zones")
    image_evs = _find_all_by_prefix(evidences, "ev-image-")

    # 1. Attachment availability & duplicate checks (never imply fraud from missing docs)
    if attachments:
        for att in attachments:
            if att.status != "ok":
                missing_mandatory = True
                issues.append(
                    ConsistencyIssue(
                        issue_id=f"missing-attachment-{att.path}",
                        field="attachments",
                        evidence_ids=[],
                        values={"path": att.path, "status": att.status},
                        comparison_rule="referenced_attachment_must_exist_and_be_readable",
                        severity="medium",
                        kind="missing_evidence",
                        handling_recommendation="Route to human_review (C-03); do not infer fraud.",
                        message=f"Referenced attachment '{att.path}' is unavailable ({att.status}).",
                    )
                )
            if att.is_duplicate:
                issues.append(
                    ConsistencyIssue(
                        issue_id=f"duplicate-attachment-{att.path}",
                        field="attachments",
                        evidence_ids=[],
                        values={"path": att.path, "sha256": att.sha256},
                        comparison_rule="attachments_should_not_duplicate_content",
                        severity="low",
                        kind="low_confidence",
                        handling_recommendation="Flag duplicate attachment for human verification.",
                        message=f"Attachment '{att.path}' duplicates another file's SHA-256 hash.",
                    )
                )

    # 2. Policy effective dates vs incident date
    if policy_facts.is_active_on_incident_date is False:
        ev_ids = [ev.evidence_id for ev in (form_date_ev, policy_dates_ev) if ev is not None]
        issues.append(
            ConsistencyIssue(
                issue_id="incident-outside-policy-dates",
                field="incident_date",
                evidence_ids=ev_ids,
                values={
                    "incident_date": form_date_ev.attributes.get("incident_date") if form_date_ev else None,
                    "effective_from": policy_dates_ev.attributes.get("effective_from") if policy_dates_ev else None,
                    "effective_to": policy_dates_ev.attributes.get("effective_to") if policy_dates_ev else None,
                },
                comparison_rule="effective_from <= incident_date <= effective_to",
                severity="high",
                kind="material_contradiction",
                handling_recommendation="Check policy validity period; coverage may not apply.",
                message="Incident date falls outside the policy effective date range.",
            )
        )

    # For excluded causes (e.g., mechanical_failure without collision), coverage is
    # deterministically excluded by policy (C-02); skip collision-estimate cross-checks.
    if not policy_facts.is_excluded_cause:
        # 3. Repair estimate presence & amount comparison
        if form_amount_ev is not None and est_amount_ev is not None:
            form_amt = float(form_amount_ev.attributes["amount_eur"])
            est_amt = float(est_amount_ev.attributes["amount_eur"])
            denom = max(form_amt, est_amt, 1.0)
            rel_diff = abs(form_amt - est_amt) / denom
            if rel_diff > tolerance:
                issues.append(
                    ConsistencyIssue(
                        issue_id="amount-mismatch",
                        field="amount_eur",
                        evidence_ids=[form_amount_ev.evidence_id, est_amount_ev.evidence_id],
                        values={
                            "form_amount_eur": form_amt,
                            "estimate_amount_eur": est_amt,
                            "relative_diff": round(rel_diff, 4),
                            "tolerance_ratio": tolerance,
                        },
                        comparison_rule="abs(form_amount - estimate_amount) / max <= tolerance",
                        severity="high",
                        kind="material_contradiction",
                        handling_recommendation="Route to fraud_review / human_review (C-04).",
                        message=(
                            f"Claimed amount ({form_amt:.2f} EUR) materially differs from repair "
                            f"estimate ({est_amt:.2f} EUR, diff={rel_diff:.1%})."
                        ),
                    )
                )
            elif rel_diff > 0:
                issues.append(
                    ConsistencyIssue(
                        issue_id="amount-within-tolerance",
                        field="amount_eur",
                        evidence_ids=[form_amount_ev.evidence_id, est_amount_ev.evidence_id],
                        values={
                            "form_amount_eur": form_amt,
                            "estimate_amount_eur": est_amt,
                            "relative_diff": round(rel_diff, 4),
                            "tolerance_ratio": tolerance,
                        },
                        comparison_rule="abs(form_amount - estimate_amount) / max <= tolerance",
                        severity="low",
                        kind="expected_variation",
                        handling_recommendation="Within configured tolerance; no review required.",
                        message=(
                            f"Minor amount difference ({form_amt:.2f} vs {est_amt:.2f} EUR) "
                            f"is within {tolerance:.0%} tolerance."
                        ),
                    )
                )
        elif form_amount_ev is not None and est_amount_ev is None:
            missing_mandatory = True
            issues.append(
                ConsistencyIssue(
                    issue_id="missing-repair-estimate",
                    field="estimate_amount",
                    evidence_ids=[form_amount_ev.evidence_id],
                    values={
                        "form_amount_eur": form_amount_ev.attributes.get("amount_eur"),
                        "estimate_amount_eur": None,
                    },
                    comparison_rule="repair_estimate_required_for_collision_claim",
                    severity="medium",
                    kind="missing_evidence",
                    handling_recommendation="Route to human_review (C-03); request repair estimate.",
                    message="Claimed repair amount has no supporting repair estimate document.",
                )
            )

        # 4. Incident date vs quote date
        if form_date_ev is not None and est_date_ev is not None:
            inc_str = form_date_ev.attributes.get("incident_date")
            quote_str = est_date_ev.attributes.get("quote_date")
            ambig_str = est_date_ev.attributes.get("ambiguous_date")
            if isinstance(ambig_str, str) and ambig_str:
                issues.append(
                    ConsistencyIssue(
                        issue_id="ambiguous-quote-date",
                        field="quote_date",
                        evidence_ids=[est_date_ev.evidence_id],
                        values={"ambiguous_date": ambig_str},
                        comparison_rule="quote_date_must_be_unambiguous",
                        severity="medium",
                        kind="low_confidence",
                        handling_recommendation="Route to human_review; ambiguous slash date cannot be verified.",
                        message=f"Quote date '{ambig_str}' is ambiguous (DD/MM vs MM/DD).",
                    )
                )
            elif isinstance(inc_str, str) and isinstance(quote_str, str):
                inc_dt = date.fromisoformat(inc_str)
                quote_dt = date.fromisoformat(quote_str)
                if quote_dt < inc_dt:
                    issues.append(
                        ConsistencyIssue(
                            issue_id="estimate-predates-incident",
                            field="quote_date",
                            evidence_ids=[form_date_ev.evidence_id, est_date_ev.evidence_id],
                            values={"incident_date": inc_str, "quote_date": quote_str},
                            comparison_rule="quote_date >= incident_date",
                            severity="high",
                            kind="material_contradiction",
                            handling_recommendation="Route to fraud_review (C-04); quote predates incident.",
                            message=f"Repair estimate date ({quote_str}) is earlier than incident date ({inc_str}).",
                        )
                    )

        # 5. Damage zone / image observations
        if image_evs:
            damaged_imgs = [ev for ev in image_evs if ev.attributes.get("damaged") is True]
            uncertain_imgs = [ev for ev in image_evs if ev.attributes.get("damaged") == "uncertain"]

            if uncertain_imgs:
                issues.append(
                    ConsistencyIssue(
                        issue_id="uncertain-image-damage",
                        field="damage_zone",
                        evidence_ids=[ev.evidence_id for ev in uncertain_imgs],
                        values={"observation": "uncertain"},
                        comparison_rule="image_damage_must_be_confirmed",
                        severity="medium",
                        kind="low_confidence",
                        handling_recommendation="Route to human_review; no vision model available for raster image.",
                        message="Raster image damage observation is 'uncertain' without a vision model.",
                    )
                )
            elif not damaged_imgs:
                # All provided images show no damage (e.g., CLM-SYN-002 front-bumper only).
                desc = (
                    form_type_ev.attributes.get("description", "") if form_type_ev else ""
                ).lower()
                img_ids = [ev.evidence_id for ev in image_evs]
                if form_type_ev is not None:
                    img_ids.append(form_type_ev.evidence_id)
                issues.append(
                    ConsistencyIssue(
                        issue_id="no-damage-confirmed-in-images",
                        field="damage_zone",
                        evidence_ids=img_ids,
                        values={"damaged_images": 0, "description": desc},
                        comparison_rule="at_least_one_image_should_confirm_reported_damage",
                        severity="medium",
                        kind="missing_evidence",
                        handling_recommendation="Route to human_review (C-03); request damage photos.",
                        message="Provided image(s) do not confirm visible damage for the reported incident.",
                    )
                )
            elif est_zones_ev is not None:
                est_zones = [str(z) for z in est_zones_ev.attributes.get("zones", [])]
                img_zones = [str(ev.attributes.get("zone", "")) for ev in damaged_imgs]
                if est_zones:
                    match_res = zones_match(est_zones, img_zones)
                    if match_res == "mismatch":
                        issues.append(
                            ConsistencyIssue(
                                issue_id="damage-zone-mismatch",
                                field="damage_zone",
                                evidence_ids=[est_zones_ev.evidence_id] + [ev.evidence_id for ev in damaged_imgs],
                                values={"estimate_zones": est_zones, "image_zones": img_zones},
                                comparison_rule="damaged_image_zone_matches_estimate_zone",
                                severity="high",
                                kind="material_contradiction",
                                handling_recommendation="Route to fraud_review / human_review (C-04).",
                                message=f"Image damage zone(s) {img_zones} do not match estimate zone(s) {est_zones}.",
                            )
                        )
                    elif match_res == "unknown":
                        issues.append(
                            ConsistencyIssue(
                                issue_id="unknown-zone-wording",
                                field="damage_zone",
                                evidence_ids=[est_zones_ev.evidence_id] + [ev.evidence_id for ev in damaged_imgs],
                                values={"estimate_zones": est_zones, "image_zones": img_zones},
                                comparison_rule="zone_wording_recognized",
                                severity="medium",
                                kind="low_confidence",
                                handling_recommendation="Route to human_review; unrecognized zone wording.",
                                message=f"Could not normalize zone wording for comparison: {est_zones} vs {img_zones}.",
                            )
                        )

    # 6. Coverage type vs incident type check (informational when excluded)
    if policy_facts.is_excluded_cause and form_type_ev is not None and policy_cov_ev is not None:
        # Excluded cause is handled deterministically by C-02, not a factual contradiction.
        pass

    # 7. Low-confidence non-image evidence check
    for ev in evidences:
        if ev.source_type != "image" and ev.confidence < cfg.min_evidence_confidence:
            issues.append(
                ConsistencyIssue(
                    issue_id=f"low-confidence-{ev.evidence_id}",
                    field="confidence",
                    evidence_ids=[ev.evidence_id],
                    values={"confidence": ev.confidence, "threshold": cfg.min_evidence_confidence},
                    comparison_rule="evidence_confidence >= min_evidence_confidence",
                    severity="medium",
                    kind="low_confidence",
                    handling_recommendation="Route to human_review due to low extraction confidence.",
                    message=f"Evidence '{ev.evidence_id}' has low confidence ({ev.confidence:.2f}).",
                )
            )

    has_contradiction = any(i.kind == "material_contradiction" for i in issues)
    has_ambiguity = any(i.kind in ("missing_evidence", "low_confidence") for i in issues)

    if has_contradiction:
        status = "inconsistent"
    elif has_ambiguity:
        status = "ambiguous"
    else:
        status = "consistent"

    issue_messages = [i.message for i in issues if i.kind != "expected_variation"]

    return ConsistencyReport(
        status=status,
        issues=issues,
        issue_messages=issue_messages,
        missing_mandatory_evidence=missing_mandatory,
    )
