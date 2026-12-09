"""Unified claim loader supporting sample-claim and synthetic-dataset layouts."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from vericlaim.errors import ErrorState, PipelineError
from vericlaim.extractors.normalize import parse_amount_value, parse_flexible_iso_date
from vericlaim.ingestion.validator import MAX_ATTACHMENT_BYTES, validate_claim
from vericlaim.schemas import NormalizedClaim, NormalizedPolicy


def _parse_optional_date(raw: Any) -> date | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    return parse_flexible_iso_date(raw)


def _load_policies_map(policies_path: Path) -> tuple[dict[str, NormalizedPolicy], list[PipelineError]]:
    if not policies_path.is_file():
        return {}, []
    try:
        raw_list = json.loads(policies_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {}, [
            PipelineError(
                code=ErrorState.INVALID_INPUT,
                stage="ingestion",
                message=f"Failed to parse policies file '{policies_path}': {exc}",
                details={"path": str(policies_path)},
            )
        ]
    if not isinstance(raw_list, list):
        return {}, [
            PipelineError(
                code=ErrorState.INVALID_INPUT,
                stage="ingestion",
                message=f"Policies file '{policies_path}' must contain a JSON array.",
            )
        ]

    policies: dict[str, NormalizedPolicy] = {}
    for item in raw_list:
        if isinstance(item, dict) and item.get("policy_id"):
            pol = NormalizedPolicy(
                policy_id=str(item["policy_id"]),
                product=str(item.get("product", "auto")),
                effective_from=_parse_optional_date(item.get("effective_from")),
                effective_to=_parse_optional_date(item.get("effective_to")),
                coverage=[str(c) for c in item.get("coverage", [])],
                deductible_eur=float(item.get("deductible_eur", 0.0)),
            )
            policies[pol.policy_id] = pol
    return policies, []


def list_claims(claims_path: Path | str) -> list[str]:
    """Return all claim IDs from a claim.json file, claims.json list, or directory."""
    path = Path(claims_path)
    if path.is_dir():
        if (path / "claim.json").is_file():
            path = path / "claim.json"
        elif (path / "claims.json").is_file():
            path = path / "claims.json"
        else:
            return []

    if not path.is_file():
        return []

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    if isinstance(payload, dict) and payload.get("claim_id"):
        return [str(payload["claim_id"])]
    if isinstance(payload, list):
        return [str(item["claim_id"]) for item in payload if isinstance(item, dict) and item.get("claim_id")]
    return []


def load_claim(
    claim_ref: Path | str,
    claim_id: str | None = None,
    policies_path: Path | None = None,
    allowed_roots: list[Path] | None = None,
    max_attachment_bytes: int = MAX_ATTACHMENT_BYTES,
) -> tuple[NormalizedClaim | None, NormalizedPolicy | None, list[PipelineError]]:
    """Load and validate a claim from sample-claim or synthetic-dataset format.

    Supports:
    - path to claim.json or its directory
    - path to claims.json (or its directory) + claim_id
    - 'path/to/claims.json#CLM-SYN-001'
    """
    ref_str = str(claim_ref)
    if "#" in ref_str and claim_id is None:
        file_part, _, fragment_id = ref_str.partition("#")
        path = Path(file_part)
        claim_id = fragment_id.strip() or None
    else:
        path = Path(ref_str)

    if path.is_dir():
        if (path / "claim.json").is_file():
            path = path / "claim.json"
        elif (path / "claims.json").is_file():
            path = path / "claims.json"

    if not path.is_file():
        return (
            None,
            None,
            [
                PipelineError(
                    code=ErrorState.INVALID_INPUT,
                    stage="ingestion",
                    message=f"Claim file not found: '{path}'.",
                    details={"path": str(path)},
                )
            ],
        )

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return (
            None,
            None,
            [
                PipelineError(
                    code=ErrorState.INVALID_INPUT,
                    stage="ingestion",
                    message=f"Invalid JSON in '{path}': {exc}",
                    details={"path": str(path)},
                )
            ],
        )

    base_dir = path.parent
    if allowed_roots is None:
        # synthetic-dataset references ../sample-claim/* inside data/
        if base_dir.name == "synthetic-dataset":
            effective_roots = [base_dir, base_dir.parent]
        else:
            effective_roots = [base_dir]
    else:
        effective_roots = allowed_roots

    if policies_path is None and (base_dir / "policies.json").is_file():
        policies_path = base_dir / "policies.json"

    policies_by_id: dict[str, NormalizedPolicy] = {}
    policy_errors: list[PipelineError] = []
    if policies_path is not None:
        policies_by_id, policy_errors = _load_policies_map(policies_path)

    raw_claim: dict[str, Any] | None = None
    source_format: str = "unknown"

    if isinstance(payload, dict):
        raw_claim = payload
        source_format = "sample_claim"
    elif isinstance(payload, list):
        source_format = "synthetic_dataset"
        if claim_id is None:
            return (
                None,
                None,
                [
                    PipelineError(
                        code=ErrorState.INVALID_INPUT,
                        stage="ingestion",
                        message="claim_id is required when loading from a claims list.",
                        details={"available_claims": list_claims(path)},
                    )
                ],
            )
        for item in payload:
            if isinstance(item, dict) and item.get("claim_id") == claim_id:
                raw_claim = item
                break
        if raw_claim is None:
            return (
                None,
                None,
                [
                    PipelineError(
                        code=ErrorState.INVALID_INPUT,
                        stage="ingestion",
                        message=f"Claim '{claim_id}' not found in '{path}'.",
                        details={"claim_id": claim_id},
                    )
                ],
            )
    else:
        return (
            None,
            None,
            [
                PipelineError(
                    code=ErrorState.INVALID_INPUT,
                    stage="ingestion",
                    message="Claim JSON root must be an object or array.",
                )
            ],
        )

    descriptors, errors = validate_claim(
        raw_claim,
        base_dir=base_dir,
        allowed_roots=effective_roots,
        policies_by_id=policies_by_id,
        max_bytes=max_attachment_bytes,
    )
    errors = policy_errors + errors

    # Build NormalizedPolicy if present
    normalized_policy: NormalizedPolicy | None = None
    inline_policy = raw_claim.get("policy")
    if isinstance(inline_policy, dict) and inline_policy.get("policy_id"):
        cov = inline_policy.get("coverage", [])
        cov_list = [cov] if isinstance(cov, str) else [str(c) for c in cov]
        normalized_policy = NormalizedPolicy(
            policy_id=str(inline_policy["policy_id"]),
            product="auto",
            coverage=cov_list,
            deductible_eur=float(inline_policy.get("deductible_eur", 0.0)),
        )
    elif isinstance(raw_claim.get("policy_id"), str):
        normalized_policy = policies_by_id.get(raw_claim["policy_id"])

    # Build NormalizedClaim when core identifiers exist (even if attachments are missing/warned)
    has_fatal_field_error = any(
        e.stage == "claim_validation" and e.code == ErrorState.INVALID_INPUT for e in errors
    )
    if has_fatal_field_error:
        return None, normalized_policy, errors

    incident = raw_claim.get("incident", {})
    raw_amount = (
        incident.get("estimated_amount_eur")
        if "estimated_amount_eur" in incident
        else raw_claim.get("estimated_amount_eur")
    )
    parsed_amount: float | None = None
    if isinstance(raw_amount, (int, float)) and not isinstance(raw_amount, bool):
        parsed_amount = float(raw_amount)
    elif isinstance(raw_amount, str):
        amt_obj = parse_amount_value(raw_amount)
        if amt_obj is not None and amt_obj.currency == "EUR":
            parsed_amount = amt_obj.amount

    normalized_claim = NormalizedClaim(
        claim_id=str(raw_claim["claim_id"]),
        domain="auto",
        declared_at=raw_claim.get("declared_at"),
        incident_date=_parse_optional_date(incident.get("date")),
        incident_type=str(incident.get("type", "collision")),
        incident_location=incident.get("location"),
        incident_description=str(incident.get("description", "")),
        estimated_amount_eur=parsed_amount,
        reported_by=str(raw_claim.get("reported_by", "policyholder")),
        policy_id=normalized_policy.policy_id if normalized_policy else raw_claim.get("policy_id"),
        policy=normalized_policy,
        attachments=descriptors,
        source_format=source_format if source_format in ("sample_claim", "synthetic_dataset") else "unknown",
    )

    return normalized_claim, normalized_policy, errors
