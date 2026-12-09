"""Claim validation for normalized VeriClaim inputs."""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path
from typing import Any

from vericlaim.errors import ErrorState, PipelineError
from vericlaim.extractors.normalize import parse_amount_value, parse_flexible_iso_date
from vericlaim.ingestion.classifier import ALLOWED_EXTENSIONS, classify_attachment
from vericlaim.schemas import AttachmentDescriptor, NormalizedClaim, NormalizedPolicy

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB default cap


def _is_within_any_root(candidate: Path, allowed_roots: list[Path]) -> bool:
    """Check whether resolved candidate path is inside at least one allowed root."""
    try:
        resolved_candidate = candidate.resolve(strict=False)
    except OSError:
        return False

    for root in allowed_roots:
        try:
            resolved_root = root.resolve(strict=False)
            resolved_candidate.relative_to(resolved_root)
            return True
        except ValueError:
            continue
    return False


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_raw_claim_fields(
    raw_claim: dict[str, Any],
    policies_by_id: dict[str, NormalizedPolicy] | None = None,
) -> list[PipelineError]:
    """Validate required fields, date ISO format, amount >= 0, policy, and attachments."""
    errors: list[PipelineError] = []

    claim_id = raw_claim.get("claim_id")
    if not isinstance(claim_id, str) or not claim_id.strip():
        errors.append(
            PipelineError(
                code=ErrorState.INVALID_INPUT,
                stage="claim_validation",
                message="Missing or empty 'claim_id'.",
                details={"field": "claim_id"},
            )
        )

    incident = raw_claim.get("incident")
    if not isinstance(incident, dict):
        errors.append(
            PipelineError(
                code=ErrorState.INVALID_INPUT,
                stage="claim_validation",
                message="Missing or invalid 'incident' object.",
                details={"field": "incident"},
            )
        )
        incident = {}

    raw_date = incident.get("date")
    if not isinstance(raw_date, str) or not raw_date.strip():
        errors.append(
            PipelineError(
                code=ErrorState.INVALID_INPUT,
                stage="claim_validation",
                message="Missing incident date.",
                details={"field": "incident.date"},
            )
        )
    else:
        if parse_flexible_iso_date(raw_date) is None:
            errors.append(
                PipelineError(
                    code=ErrorState.INVALID_INPUT,
                    stage="claim_validation",
                    message=f"Invalid ISO incident date: '{raw_date}'.",
                    details={"field": "incident.date", "value": raw_date},
                )
            )

    # Estimated amount can live inside incident (sample-claim) or top-level (synthetic-dataset).
    raw_amount = (
        incident.get("estimated_amount_eur")
        if "estimated_amount_eur" in incident
        else raw_claim.get("estimated_amount_eur")
    )
    parsed_num: float | None = None
    if isinstance(raw_amount, (int, float)) and not isinstance(raw_amount, bool):
        parsed_num = float(raw_amount)
    elif isinstance(raw_amount, str):
        parsed_amt = parse_amount_value(raw_amount)
        if parsed_amt is not None and parsed_amt.currency == "EUR":
            parsed_num = parsed_amt.amount

    if parsed_num is None:
        errors.append(
            PipelineError(
                code=ErrorState.INVALID_INPUT,
                stage="claim_validation",
                message="Estimated amount must be a numeric value >= 0.",
                details={"field": "estimated_amount_eur", "value": raw_amount},
            )
        )
    elif parsed_num < 0:
        errors.append(
            PipelineError(
                code=ErrorState.INVALID_INPUT,
                stage="claim_validation",
                message=f"Estimated amount must be >= 0 (got {raw_amount}).",
                details={"field": "estimated_amount_eur", "value": raw_amount},
            )
        )

    # Policy check: either inline policy dict or policy_id lookup in policies_by_id.
    inline_policy = raw_claim.get("policy")
    policy_id = raw_claim.get("policy_id")
    if isinstance(inline_policy, dict):
        if not inline_policy.get("policy_id"):
            errors.append(
                PipelineError(
                    code=ErrorState.INVALID_INPUT,
                    stage="claim_validation",
                    message="Inline policy is missing 'policy_id'.",
                    details={"field": "policy.policy_id"},
                )
            )
    elif isinstance(policy_id, str) and policy_id.strip():
        if policies_by_id is None or policy_id not in policies_by_id:
            errors.append(
                PipelineError(
                    code=ErrorState.INVALID_INPUT,
                    stage="claim_validation",
                    message=f"Unknown policy_id '{policy_id}'.",
                    details={"field": "policy_id", "policy_id": policy_id},
                )
            )
    else:
        errors.append(
            PipelineError(
                code=ErrorState.INVALID_INPUT,
                stage="claim_validation",
                message="Missing policy or policy_id.",
                details={"field": "policy"},
            )
        )

    attachments = raw_claim.get("attachments")
    if not isinstance(attachments, list):
        errors.append(
            PipelineError(
                code=ErrorState.INVALID_INPUT,
                stage="claim_validation",
                message="Missing or invalid 'attachments' list.",
                details={"field": "attachments"},
            )
        )

    return errors


def validate_attachments(
    raw_attachments: list[Any],
    base_dir: Path,
    allowed_roots: list[Path],
    max_bytes: int = MAX_ATTACHMENT_BYTES,
) -> tuple[list[AttachmentDescriptor], list[PipelineError]]:
    """Validate attachment paths, prevent traversal/symlink escapes, and detect SHA-256 duplicates.

    Never drops missing attachments; always records an AttachmentDescriptor with explicit status.
    """
    descriptors: list[AttachmentDescriptor] = []
    errors: list[PipelineError] = []
    seen_hashes: dict[str, str] = {}

    for entry in raw_attachments:
        if isinstance(entry, dict):
            rel_path = str(entry.get("path", "")).strip()
            declared_type = entry.get("type")
        elif isinstance(entry, str):
            rel_path = entry.strip()
            declared_type = None
        else:
            errors.append(
                PipelineError(
                    code=ErrorState.INVALID_INPUT,
                    stage="attachment_validation",
                    message="Attachment entry must be a string path or {type, path} object.",
                    details={"entry": str(entry)},
                )
            )
            continue

        if not rel_path:
            errors.append(
                PipelineError(
                    code=ErrorState.INVALID_INPUT,
                    stage="attachment_validation",
                    message="Empty attachment path.",
                )
            )
            continue

        candidate = Path(rel_path)
        if candidate.is_absolute():
            descriptors.append(
                AttachmentDescriptor(
                    path=rel_path,
                    declared_type=declared_type,
                    extension=candidate.suffix.lower(),
                    exists=False,
                    readable=False,
                    status="path_escape",
                )
            )
            errors.append(
                PipelineError(
                    code=ErrorState.INVALID_INPUT,
                    stage="attachment_validation",
                    message=f"Absolute attachment path rejected: '{rel_path}'.",
                    details={"path": rel_path},
                )
            )
            continue

        joined = base_dir / candidate
        if not _is_within_any_root(joined, allowed_roots):
            descriptors.append(
                AttachmentDescriptor(
                    path=rel_path,
                    declared_type=declared_type,
                    extension=candidate.suffix.lower(),
                    exists=False,
                    readable=False,
                    status="path_escape",
                )
            )
            errors.append(
                PipelineError(
                    code=ErrorState.INVALID_INPUT,
                    stage="attachment_validation",
                    message=f"Path traversal or symlink escape rejected: '{rel_path}'.",
                    details={"path": rel_path},
                )
            )
            continue

        resolved = joined.resolve(strict=False)
        detected_modality, ext, warnings = classify_attachment(
            rel_path,
            resolved_path=resolved if resolved.exists() else None,
            declared_type=declared_type,
        )

        if not resolved.exists() or not resolved.is_file():
            descriptors.append(
                AttachmentDescriptor(
                    path=rel_path,
                    resolved_path=str(resolved),
                    declared_type=declared_type,
                    detected_modality=detected_modality,
                    extension=ext,
                    exists=False,
                    readable=False,
                    status="missing_attachment",
                    warnings=warnings,
                )
            )
            errors.append(
                PipelineError(
                    code=ErrorState.MISSING_ATTACHMENT,
                    stage="attachment_validation",
                    message=f"Attachment not found: '{rel_path}'.",
                    details={"path": rel_path},
                )
            )
            continue

        if ext not in ALLOWED_EXTENSIONS:
            descriptors.append(
                AttachmentDescriptor(
                    path=rel_path,
                    resolved_path=str(resolved),
                    declared_type=declared_type,
                    detected_modality=detected_modality,
                    extension=ext,
                    exists=True,
                    readable=False,
                    status="unsupported_type",
                    warnings=warnings,
                )
            )
            errors.append(
                PipelineError(
                    code=ErrorState.UNSUPPORTED_TYPE,
                    stage="attachment_validation",
                    message=f"Unsupported attachment extension '{ext}' for '{rel_path}'.",
                    details={"path": rel_path, "extension": ext},
                )
            )
            continue

        try:
            size = resolved.stat().st_size
            with resolved.open("rb") as fh:
                fh.read(1)
        except OSError as exc:
            descriptors.append(
                AttachmentDescriptor(
                    path=rel_path,
                    resolved_path=str(resolved),
                    declared_type=declared_type,
                    detected_modality=detected_modality,
                    extension=ext,
                    exists=True,
                    readable=False,
                    status="unreadable",
                    warnings=warnings,
                )
            )
            errors.append(
                PipelineError(
                    code=ErrorState.EXTRACTION_FAILED,
                    stage="attachment_validation",
                    message=f"Attachment unreadable '{rel_path}': {exc}",
                    details={"path": rel_path},
                )
            )
            continue

        if size == 0:
            descriptors.append(
                AttachmentDescriptor(
                    path=rel_path,
                    resolved_path=str(resolved),
                    declared_type=declared_type,
                    detected_modality=detected_modality,
                    extension=ext,
                    exists=True,
                    readable=True,
                    status="empty",
                    size_bytes=0,
                    warnings=warnings,
                )
            )
            errors.append(
                PipelineError(
                    code=ErrorState.LOW_QUALITY,
                    stage="attachment_validation",
                    message=f"Attachment is empty (0 bytes): '{rel_path}'.",
                    details={"path": rel_path},
                )
            )
            continue

        if size > max_bytes:
            descriptors.append(
                AttachmentDescriptor(
                    path=rel_path,
                    resolved_path=str(resolved),
                    declared_type=declared_type,
                    detected_modality=detected_modality,
                    extension=ext,
                    exists=True,
                    readable=False,
                    status="unreadable",
                    size_bytes=size,
                    warnings=warnings,
                )
            )
            errors.append(
                PipelineError(
                    code=ErrorState.INVALID_INPUT,
                    stage="attachment_validation",
                    message=f"Attachment exceeds {max_bytes} bytes cap: '{rel_path}' ({size} bytes).",
                    details={"path": rel_path, "size_bytes": size},
                )
            )
            continue

        sha = _sha256_file(resolved)
        is_duplicate = sha in seen_hashes
        if is_duplicate:
            warnings.append(f"Duplicate content (SHA-256 matches '{seen_hashes[sha]}').")
            errors.append(
                PipelineError(
                    code=ErrorState.INVALID_INPUT,
                    stage="attachment_validation",
                    message=f"Duplicate attachment content detected: '{rel_path}' matches '{seen_hashes[sha]}'.",
                    details={"path": rel_path, "duplicate_of": seen_hashes[sha], "sha256": sha},
                )
            )
        else:
            seen_hashes[sha] = rel_path

        descriptors.append(
            AttachmentDescriptor(
                path=rel_path,
                resolved_path=str(resolved),
                declared_type=declared_type,
                detected_modality=detected_modality,
                extension=ext,
                exists=True,
                readable=True,
                status="ok",
                size_bytes=size,
                sha256=sha,
                is_duplicate=is_duplicate,
                warnings=warnings,
            )
        )

    return descriptors, errors


def validate_claim(
    raw_claim: dict[str, Any],
    base_dir: Path,
    allowed_roots: list[Path],
    policies_by_id: dict[str, NormalizedPolicy] | None = None,
    max_bytes: int = MAX_ATTACHMENT_BYTES,
) -> tuple[list[AttachmentDescriptor], list[PipelineError]]:
    """Run full deterministic validation on a raw claim dict and its attachments."""
    errors = validate_raw_claim_fields(raw_claim, policies_by_id=policies_by_id)
    raw_attachments = raw_claim.get("attachments")
    if isinstance(raw_attachments, list):
        descriptors, att_errors = validate_attachments(
            raw_attachments,
            base_dir=base_dir,
            allowed_roots=allowed_roots,
            max_bytes=max_bytes,
        )
        errors.extend(att_errors)
    else:
        descriptors = []
    return descriptors, errors
