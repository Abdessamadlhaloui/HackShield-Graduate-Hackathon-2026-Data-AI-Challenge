"""Strict deterministic citation validator for evidence IDs and policy clause IDs."""

from __future__ import annotations

import re

from vericlaim.errors import ErrorState, PipelineError
from vericlaim.schemas import ClaimDecision, EvidenceStore, PolicyClause

_EVIDENCE_ID_RE = re.compile(r"^ev-[a-z0-9-]+$")
_CLAUSE_ID_RE = re.compile(r"^C-\d+$")


def validate_citations(
    evidence_ids: list[str],
    clause_ids: list[str],
    store: EvidenceStore,
    clauses: list[PolicyClause],
) -> tuple[bool, list[PipelineError]]:
    """Verify every evidence_id exists in store and every clause_id exists in clauses.

    Rejects unknown, malformed, duplicate, or dangling IDs with CITATION_INVALID.
    Never silently removes or repairs a citation.
    """
    errors: list[PipelineError] = []
    valid_ev_ids = {ev.evidence_id for ev in store.evidences}
    valid_clause_ids = {c.clause_id for c in clauses}

    seen_ev: set[str] = set()
    for ev_id in evidence_ids:
        if not isinstance(ev_id, str) or not _EVIDENCE_ID_RE.match(ev_id):
            errors.append(
                PipelineError(
                    code=ErrorState.CITATION_INVALID,
                    stage="citation_validation",
                    message=f"Malformed evidence citation ID: '{ev_id}'.",
                    details={"citation": ev_id, "kind": "evidence"},
                )
            )
            continue
        if ev_id in seen_ev:
            errors.append(
                PipelineError(
                    code=ErrorState.CITATION_INVALID,
                    stage="citation_validation",
                    message=f"Duplicate evidence citation ID: '{ev_id}'.",
                    details={"citation": ev_id, "kind": "evidence"},
                )
            )
            continue
        seen_ev.add(ev_id)
        if ev_id not in valid_ev_ids:
            errors.append(
                PipelineError(
                    code=ErrorState.CITATION_INVALID,
                    stage="citation_validation",
                    message=f"Dangling/invented evidence citation '{ev_id}' not found in EvidenceStore.",
                    details={"citation": ev_id, "kind": "evidence"},
                )
            )

    seen_cl: set[str] = set()
    for cl_id in clause_ids:
        if not isinstance(cl_id, str) or not _CLAUSE_ID_RE.match(cl_id):
            errors.append(
                PipelineError(
                    code=ErrorState.CITATION_INVALID,
                    stage="citation_validation",
                    message=f"Malformed policy clause citation ID: '{cl_id}'.",
                    details={"citation": cl_id, "kind": "clause"},
                )
            )
            continue
        if cl_id in seen_cl:
            errors.append(
                PipelineError(
                    code=ErrorState.CITATION_INVALID,
                    stage="citation_validation",
                    message=f"Duplicate policy clause citation ID: '{cl_id}'.",
                    details={"citation": cl_id, "kind": "clause"},
                )
            )
            continue
        seen_cl.add(cl_id)
        if cl_id not in valid_clause_ids:
            errors.append(
                PipelineError(
                    code=ErrorState.CITATION_INVALID,
                    stage="citation_validation",
                    message=f"Unknown policy clause citation '{cl_id}' not found in parsed clauses.",
                    details={"citation": cl_id, "kind": "clause"},
                )
            )

    return len(errors) == 0, errors


def validate_decision_citations(
    decision: ClaimDecision,
    store: EvidenceStore,
    clauses: list[PolicyClause],
) -> tuple[bool, list[PipelineError]]:
    """Validate all citations attached to a ClaimDecision (ev-* and C-*)."""
    errors: list[PipelineError] = []
    for bad in decision.citations.unrecognized_ids:
        errors.append(
            PipelineError(
                code=ErrorState.CITATION_INVALID,
                stage="citation_validation",
                message=f"Unrecognized citation format '{bad}'. Expected 'ev-*' or 'C-*'.",
                details={"citation": bad},
            )
        )

    ok, sub_errors = validate_citations(
        decision.citations.evidence_ids,
        decision.citations.clause_ids,
        store,
        clauses,
    )
    all_errors = errors + sub_errors
    return (ok and not errors), all_errors
