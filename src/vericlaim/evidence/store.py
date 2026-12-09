"""EvidenceStore assembler and audit persistence helpers (fail-closed)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from vericlaim.errors import ErrorState, PipelineError
from vericlaim.evidence.validator import validate_evidence_store_json
from vericlaim.extractors.base import slugify_id
from vericlaim.schemas import (
    AttachmentDescriptor,
    ConsistencySummary,
    EvidenceItem,
    EvidenceStore,
    FraudSummary,
)


def missing_attachment_to_evidence(att: AttachmentDescriptor, index: int = 0) -> EvidenceItem:
    """Represent a missing/unusable attachment as a schema-compliant 'form' EvidenceItem."""
    stem = slugify_id(Path(att.path).stem or f"att-{index}")
    suffix = f"-{index}" if index > 0 else ""
    return EvidenceItem(
        evidence_id=f"ev-form-missing-{stem}{suffix}",
        source_type="form",
        source_ref=f"claim.json#/attachments/{att.path}",
        claim=f"Piece justificative referencee '{att.path}' absente ou inutilisable ({att.status}).",
        confidence=1.0,
        attributes={
            "missing": True,
            "attachment_path": att.path,
            "attachment_status": att.status,
        },
    )


def build_evidence_store(
    claim_id: str,
    evidences: list[EvidenceItem | dict[str, Any]],
    fraud: FraudSummary | dict[str, Any],
    consistency: ConsistencySummary | dict[str, Any],
    missing_attachments: list[AttachmentDescriptor] | None = None,
    schema_path: Path | None = None,
) -> tuple[EvidenceStore | None, list[PipelineError]]:
    """Assemble and validate EvidenceStore against the official JSON schema (fail-closed).

    Never repairs or drops invalid items; returns (None, errors) on any schema/duplicate error.
    """
    raw_evidences: list[dict[str, Any]] = []
    for item in evidences:
        if isinstance(item, EvidenceItem):
            raw_evidences.append(item.model_dump(exclude_none=True))
        elif isinstance(item, dict):
            raw_evidences.append(dict(item))
        else:
            return None, [
                PipelineError(
                    code=ErrorState.SCHEMA_INVALID,
                    stage="evidence_store_build",
                    message=f"Invalid evidence item type: {type(item).__name__}.",
                )
            ]

    if missing_attachments:
        for idx, att in enumerate(missing_attachments):
            if att.status != "ok":
                obs = missing_attachment_to_evidence(att, index=idx)
                raw_evidences.append(obs.model_dump(exclude_none=True))

    raw_fraud = fraud.model_dump() if isinstance(fraud, FraudSummary) else dict(fraud)
    raw_consistency = (
        consistency.model_dump()
        if isinstance(consistency, ConsistencySummary)
        else dict(consistency)
    )

    payload: dict[str, Any] = {
        "claim_id": claim_id,
        "domain": "auto",
        "evidences": raw_evidences,
        "fraud": raw_fraud,
        "consistency": raw_consistency,
    }

    return validate_evidence_store_json(payload, schema_path=schema_path)


def save_evidence_store(store: EvidenceStore, output_path: Path) -> Path:
    """Persist a validated EvidenceStore as formatted JSON for auditability."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(store.model_dump(exclude_none=True), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return output_path
