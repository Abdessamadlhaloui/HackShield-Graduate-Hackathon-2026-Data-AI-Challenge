"""Shared base types and helpers for specialized extraction agents."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from vericlaim.errors import PipelineError
from vericlaim.schemas import EvidenceItem


def slugify_id(value: str) -> str:
    """Convert arbitrary text into a lowercase [a-z0-9-] slug for evidence_id."""
    cleaned = re.sub(r"[^a-z0-9-]+", "-", value.lower()).strip("-")
    return cleaned or "item"


@dataclass
class ExtractionResult:
    """Standardized output returned by every specialized extraction agent."""

    status: Literal["ok", "low_quality", "extraction_failed"]
    evidences: list[EvidenceItem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[PipelineError] = field(default_factory=list)
