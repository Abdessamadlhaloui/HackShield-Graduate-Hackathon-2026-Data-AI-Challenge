"""Explicit error states and pipeline error structures for VeriClaim."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ErrorState(str, Enum):
    """Canonical pipeline error states."""

    INVALID_INPUT = "invalid_input"
    MISSING_ATTACHMENT = "missing_attachment"
    UNSUPPORTED_TYPE = "unsupported_type"
    LOW_QUALITY = "low_quality"
    EXTRACTION_FAILED = "extraction_failed"
    SCHEMA_INVALID = "schema_invalid"
    CITATION_INVALID = "citation_invalid"
    NEEDS_HUMAN_REVIEW = "needs_human_review"


@dataclass(frozen=True)
class PipelineError:
    """Structured non-silent error emitted by any pipeline stage."""

    code: ErrorState
    stage: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize error to a plain dictionary."""
        return {
            "code": self.code.value,
            "stage": self.stage,
            "message": self.message,
            "details": dict(self.details),
        }
