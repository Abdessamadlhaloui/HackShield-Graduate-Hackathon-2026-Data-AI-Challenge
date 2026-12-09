"""Deterministic extractor for normalized claim forms and policy metadata."""

from __future__ import annotations

from vericlaim.extractors.base import ExtractionResult
from vericlaim.schemas import EvidenceItem, NormalizedClaim, NormalizedPolicy


def extract_form_and_policy_evidences(
    claim: NormalizedClaim,
    policy: NormalizedPolicy | None,
) -> ExtractionResult:
    """Convert validated claim form fields and policy metadata into EvidenceItems.

    Claim form fields use source_type='form'; policy facts use source_type='contract'.
    Absent optional fields are never invented.
    """
    evidences: list[EvidenceItem] = []
    warnings: list[str] = []

    if claim.incident_date is not None:
        iso_date = claim.incident_date.isoformat()
        evidences.append(
            EvidenceItem(
                evidence_id="ev-form-incident-date",
                source_type="form",
                source_ref="claim.json#/incident/date",
                claim=f"La date du sinistre declaree est le {iso_date}.",
                confidence=1.0,
                attributes={"incident_date": iso_date},
            )
        )

    if claim.incident_description or claim.incident_type:
        evidences.append(
            EvidenceItem(
                evidence_id="ev-form-incident-type",
                source_type="form",
                source_ref="claim.json#/incident/description",
                claim=(
                    f"Sinistre declare de type '{claim.incident_type}': "
                    f"{claim.incident_description}"
                ).strip(),
                confidence=1.0,
                attributes={
                    "incident_type": claim.incident_type,
                    "description": claim.incident_description,
                    "location": claim.incident_location,
                },
            )
        )

    if claim.estimated_amount_eur is not None:
        evidences.append(
            EvidenceItem(
                evidence_id="ev-form-estimated-amount",
                source_type="form",
                source_ref="claim.json#/estimated_amount_eur",
                claim=f"Le montant estime declare dans le formulaire est de {claim.estimated_amount_eur:.2f} EUR.",
                confidence=1.0,
                attributes={"amount_eur": claim.estimated_amount_eur},
            )
        )

    if policy is not None:
        coverage_str = ", ".join(policy.coverage) if policy.coverage else "aucune"
        evidences.append(
            EvidenceItem(
                evidence_id="ev-contract-policy-coverage",
                source_type="contract",
                source_ref=f"{policy.policy_id}#coverage",
                claim=f"La police {policy.policy_id} couvre: {coverage_str}.",
                confidence=1.0,
                attributes={
                    "policy_id": policy.policy_id,
                    "product": policy.product,
                    "coverage": list(policy.coverage),
                },
            )
        )
        evidences.append(
            EvidenceItem(
                evidence_id="ev-contract-policy-deductible",
                source_type="contract",
                source_ref=f"{policy.policy_id}#deductible_eur",
                claim=f"La franchise contractuelle de la police {policy.policy_id} est de {policy.deductible_eur:.2f} EUR.",
                confidence=1.0,
                attributes={
                    "policy_id": policy.policy_id,
                    "deductible_eur": policy.deductible_eur,
                },
            )
        )
        if policy.effective_from is not None and policy.effective_to is not None:
            eff_from = policy.effective_from.isoformat()
            eff_to = policy.effective_to.isoformat()
            evidences.append(
                EvidenceItem(
                    evidence_id="ev-contract-policy-dates",
                    source_type="contract",
                    source_ref=f"{policy.policy_id}#effective_dates",
                    claim=f"La police {policy.policy_id} est active du {eff_from} au {eff_to}.",
                    confidence=1.0,
                    attributes={
                        "policy_id": policy.policy_id,
                        "effective_from": eff_from,
                        "effective_to": eff_to,
                    },
                )
            )
    else:
        warnings.append("No normalized policy metadata provided to form_extractor.")

    return ExtractionResult(status="ok", evidences=evidences, warnings=warnings)
