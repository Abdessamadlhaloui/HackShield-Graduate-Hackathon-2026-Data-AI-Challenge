"""EvidenceStore validation against official JSON Schema Draft 2020-12 and Pydantic."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from pydantic import ValidationError

from vericlaim.errors import ErrorState, PipelineError
from vericlaim.schemas import EvidenceStore


def default_schema_path() -> Path:
    """Return path to contracts/evidence-store.schema.json relative to repo root."""
    return Path(__file__).resolve().parents[3] / "contracts" / "evidence-store.schema.json"


def load_evidence_store_schema(schema_path: Path | None = None) -> dict[str, Any]:
    """Load the official EvidenceStore JSON schema without modifying it."""
    path = schema_path or default_schema_path()
    return json.loads(path.read_text(encoding="utf-8"))


def validate_evidence_store_json(
    obj: Any,
    schema_path: Path | None = None,
) -> tuple[EvidenceStore | None, list[PipelineError]]:
    """Validate a raw EvidenceStore dict using JSON Schema Draft 2020-12 AND Pydantic.

    Also enforces unique evidence_id values across evidences.
    Returns (EvidenceStore, []) when valid, or (None, [PipelineError(...)]) when invalid.
    """
    errors: list[PipelineError] = []

    if not isinstance(obj, dict):
        return None, [
            PipelineError(
                code=ErrorState.SCHEMA_INVALID,
                stage="evidence_store_validation",
                message="EvidenceStore payload must be a JSON object.",
                details={"received_type": type(obj).__name__},
            )
        ]

    schema = load_evidence_store_schema(schema_path)
    validator = Draft202012Validator(schema)
    for err in sorted(validator.iter_errors(obj), key=lambda e: list(e.path)):
        errors.append(
            PipelineError(
                code=ErrorState.SCHEMA_INVALID,
                stage="evidence_store_validation",
                message=err.message,
                details={
                    "validator": "jsonschema_draft_2020_12",
                    "path": [str(part) for part in err.path],
                },
            )
        )

    # Check unique evidence_id explicitly even if schema validation passes/fails.
    evidences = obj.get("evidences")
    if isinstance(evidences, list):
        seen: set[str] = set()
        for idx, item in enumerate(evidences):
            if isinstance(item, dict):
                ev_id = item.get("evidence_id")
                if isinstance(ev_id, str):
                    if ev_id in seen:
                        errors.append(
                            PipelineError(
                                code=ErrorState.SCHEMA_INVALID,
                                stage="evidence_store_validation",
                                message=f"Duplicate evidence_id '{ev_id}' at index {idx}.",
                                details={
                                    "validator": "uniqueness",
                                    "evidence_id": ev_id,
                                    "index": idx,
                                },
                            )
                        )
                    seen.add(ev_id)

    parsed_store: EvidenceStore | None = None
    try:
        parsed_store = EvidenceStore.model_validate(obj)
    except ValidationError as exc:
        for pydantic_err in exc.errors():
            errors.append(
                PipelineError(
                    code=ErrorState.SCHEMA_INVALID,
                    stage="evidence_store_validation",
                    message=pydantic_err.get("msg", "Pydantic validation error"),
                    details={
                        "validator": "pydantic",
                        "loc": [str(p) for p in pydantic_err.get("loc", ())],
                        "type": pydantic_err.get("type", ""),
                    },
                )
            )

    if errors:
        return None, errors
    return parsed_store, []
