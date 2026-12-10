"""Policy clause parser, coverage vocabulary normalization, and clause ID validator."""

from __future__ import annotations

import re
from pathlib import Path

from vericlaim.errors import ErrorState, PipelineError
from vericlaim.extractors.normalize import strip_accents
from vericlaim.schemas import PolicyClause

# Explicit documented alias map normalizing French/English coverage labels.
COVERAGE_ALIAS_MAP: dict[str, str] = {
    "dommages collision": "collision_damage",
    "collision": "collision_damage",
    "collision_damage": "collision_damage",
    "vol": "theft",
    "theft": "theft",
    "bris de glace": "glass",
    "glass": "glass",
    "responsabilite civile": "third_party_liability",
    "third_party_liability": "third_party_liability",
}

_CLAUSE_HEADING_RE = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]+)?(?:Clause[ \t]+)?(C-\d+)[ \t]*(?:[-:]|[ \t])[ \t]*(.+?)[ \t]*$",
    re.IGNORECASE,
)


def normalize_coverage_name(raw_name: str) -> str:
    """Normalize a policy coverage label using accent folding and COVERAGE_ALIAS_MAP."""
    key = strip_accents(raw_name).strip().lower()
    return COVERAGE_ALIAS_MAP.get(key, key.replace(" ", "_"))


def default_contract_path() -> Path:
    """Return path to data/synthetic-dataset/contracts/auto-policy-synthetic.md."""
    return (
        Path(__file__).resolve().parents[3]
        / "data"
        / "synthetic-dataset"
        / "contracts"
        / "auto-policy-synthetic.md"
    )


def _extract_keywords(heading: str, text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9_]{3,}", f"{heading} {text}".lower())
    # Preserve order while deduplicating
    return list(dict.fromkeys(tokens))


def parse_policy_clauses(contract_path: Path | None = None) -> list[PolicyClause]:
    """Parse '## Clause C-XX - Heading' sections verbatim from the contract Markdown."""
    path = contract_path or default_contract_path()
    lines = path.read_text(encoding="utf-8").splitlines()
    filename = path.name

    clauses: list[PolicyClause] = []
    current_id: str | None = None
    current_heading: str = ""
    current_start_line: int = 0
    current_body: list[str] = []

    def _flush(end_line: int) -> None:
        if current_id is None:
            return
        body_text = "\n".join(current_body).strip()
        clauses.append(
            PolicyClause(
                clause_id=current_id,
                heading=current_heading,
                text=body_text,
                source_location=f"{filename}#L{current_start_line}-L{end_line}",
                keywords=_extract_keywords(current_heading, body_text),
            )
        )

    for line_no, line in enumerate(lines, start=1):
        match = _CLAUSE_HEADING_RE.match(line)
        if match:
            _flush(line_no - 1)
            current_id = match.group(1).strip()
            current_heading = match.group(2).strip()
            current_start_line = line_no
            current_body = []
        elif current_id is not None:
            current_body.append(line)

    _flush(len(lines))
    if not clauses:
        raise ValueError(f"No valid 'C-XX' clauses parsed from '{path}'.")
    return clauses


def validate_clause_ids(
    clause_ids: list[str],
    clauses: list[PolicyClause],
) -> tuple[list[str], list[PipelineError]]:
    """Verify every cited clause ID exists in the parsed contract; reject unknown IDs."""
    valid_ids = {c.clause_id for c in clauses}
    accepted: list[str] = []
    errors: list[PipelineError] = []

    for cid in clause_ids:
        if cid in valid_ids:
            if cid not in accepted:
                accepted.append(cid)
        else:
            errors.append(
                PipelineError(
                    code=ErrorState.CITATION_INVALID,
                    stage="policy_citation_validation",
                    message=f"Unknown policy clause ID '{cid}' not found in parsed contract.",
                    details={"clause_id": cid, "valid_clause_ids": sorted(valid_ids)},
                )
            )
    return accepted, errors
