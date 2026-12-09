"""Deterministic extractor for .txt and .pdf repair estimate documents.

All document text is treated strictly as untrusted data.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pymupdf  # PyMuPDF

from vericlaim.errors import ErrorState, PipelineError
from vericlaim.extractors.base import ExtractionResult
from vericlaim.schemas import AttachmentDescriptor, EvidenceItem

# Exact labelled regex patterns (case-insensitive, line-anchored)
_RE_AMOUNT = re.compile(
    r"(?im)^\s*(?:montant\s+total\s+ttc|montant\s+ttc|total\s+ttc|montant)\s*:\s*([0-9]+(?:[.,\s][0-9]{1,3})*)\s*(?:eur|€)?\b"
)
_RE_QUOTE_DATE = re.compile(
    r"(?im)^\s*(?:date\s+du\s+devis|date\s+devis|date)\s*:\s*(\d{4}-\d{2}-\d{2})\b"
)
_RE_REFERENCE = re.compile(r"(?im)^\s*(?:reference|référence|ref)\s*:\s*(.+?)\s*$")
_RE_VEHICLE = re.compile(r"(?im)^\s*(?:vehicule|véhicule)\s*:\s*(.+?)\s*$")
_RE_ZONES = re.compile(r"(?im)^\s*(?:zone|zones)\s*:\s*(.+?)\s*$")


def _parse_amount(raw: str) -> float | None:
    cleaned = raw.replace(" ", "").replace("\u00a0", "").replace(",", ".")
    try:
        val = float(cleaned)
    except ValueError:
        return None
    return val if val >= 0 else None


def _split_zones(raw_zone: str) -> list[str]:
    parts = re.split(r"\s*(?:,|;|\bet\b|\band\b)\s*", raw_zone, flags=re.IGNORECASE)
    return [p.strip() for p in parts if p.strip()]


def _read_text_attachment(file_path: Path) -> tuple[str | None, PipelineError | None]:
    try:
        raw_bytes = file_path.read_bytes()
    except OSError as exc:
        return None, PipelineError(
            code=ErrorState.EXTRACTION_FAILED,
            stage="document_extractor",
            message=f"Failed to read text document '{file_path.name}': {exc}",
            details={"path": str(file_path)},
        )

    if not raw_bytes:
        return None, PipelineError(
            code=ErrorState.LOW_QUALITY,
            stage="document_extractor",
            message=f"Text document '{file_path.name}' is empty.",
            details={"path": str(file_path)},
        )

    try:
        text = raw_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        return None, PipelineError(
            code=ErrorState.EXTRACTION_FAILED,
            stage="document_extractor",
            message=f"Document '{file_path.name}' is not valid UTF-8 text: {exc}",
            details={"path": str(file_path)},
        )

    if not text.strip():
        return None, PipelineError(
            code=ErrorState.LOW_QUALITY,
            stage="document_extractor",
            message=f"Text document '{file_path.name}' contains only whitespace.",
            details={"path": str(file_path)},
        )
    return text, None


def _read_pdf_attachment(file_path: Path) -> tuple[str | None, PipelineError | None]:
    try:
        with pymupdf.open(file_path) as doc:
            pages = [page.get_text("text") for page in doc]
    except Exception as exc:
        return None, PipelineError(
            code=ErrorState.EXTRACTION_FAILED,
            stage="document_extractor",
            message=f"Failed to parse PDF '{file_path.name}': {exc}",
            details={"path": str(file_path)},
        )

    text = "\n".join(pages)
    if not text.strip():
        return None, PipelineError(
            code=ErrorState.LOW_QUALITY,
            stage="document_extractor",
            message=f"PDF '{file_path.name}' yielded empty text (possible scanned or blank PDF).",
            details={"path": str(file_path)},
        )
    return text, None


def extract_document_evidences(
    attachment: AttachmentDescriptor,
    doc_index: int = 0,
) -> ExtractionResult:
    """Extract structured repair-estimate evidence from a .txt or .pdf attachment.

    Confidence scale:
    - 0.95: exact labelled regex match (e.g. 'Montant total TTC: 1850 EUR')
    - 0.70: inferred/fallback match (reserved when not exact labelled)
    """
    if attachment.status != "ok" or not attachment.resolved_path:
        return ExtractionResult(
            status="extraction_failed",
            warnings=[f"Skipped document '{attachment.path}' with status '{attachment.status}'."],
        )

    file_path = Path(attachment.resolved_path)
    if attachment.detected_modality == "pdf" or attachment.extension == ".pdf":
        text, err = _read_pdf_attachment(file_path)
    else:
        text, err = _read_text_attachment(file_path)

    if err is not None or text is None:
        status = "low_quality" if (err and err.code == ErrorState.LOW_QUALITY) else "extraction_failed"
        return ExtractionResult(
            status=status,
            errors=[err] if err else [],
            warnings=[err.message] if err else [],
        )

    filename = Path(attachment.path).name
    prefix = "ev-pdf-estimate" if doc_index == 0 else f"ev-pdf-estimate-{doc_index + 1}"
    evidences: list[EvidenceItem] = []
    warnings: list[str] = list(attachment.warnings)

    if m_amount := _RE_AMOUNT.search(text):
        amount_val = _parse_amount(m_amount.group(1))
        if amount_val is not None:
            evidences.append(
                EvidenceItem(
                    evidence_id=f"{prefix}-amount",
                    source_type="pdf",
                    source_ref=f"{filename}#Montant total TTC",
                    claim=f"Le devis de reparation ({filename}) indique un montant de {amount_val:.2f} EUR TTC.",
                    confidence=0.95,
                    attributes={
                        "amount_eur": amount_val,
                        "raw_span": m_amount.group(0).strip(),
                    },
                )
            )

    if m_date := _RE_QUOTE_DATE.search(text):
        raw_date = m_date.group(1).strip()
        try:
            iso_date = date.fromisoformat(raw_date).isoformat()
            evidences.append(
                EvidenceItem(
                    evidence_id=f"{prefix}-date",
                    source_type="pdf",
                    source_ref=f"{filename}#Date du devis",
                    claim=f"Le devis ({filename}) est date du {iso_date}.",
                    confidence=0.95,
                    attributes={
                        "quote_date": iso_date,
                        "raw_span": m_date.group(0).strip(),
                    },
                )
            )
        except ValueError:
            warnings.append(f"Invalid quote date format in '{filename}': '{raw_date}'.")

    if m_zones := _RE_ZONES.search(text):
        zones = _split_zones(m_zones.group(1))
        if zones:
            evidences.append(
                EvidenceItem(
                    evidence_id=f"{prefix}-zones",
                    source_type="pdf",
                    source_ref=f"{filename}#Zone",
                    claim=f"Le devis ({filename}) mentionne les zones: {', '.join(zones)}.",
                    confidence=0.95,
                    attributes={
                        "zones": zones,
                        "raw_span": m_zones.group(0).strip(),
                    },
                )
            )

    if m_ref := _RE_REFERENCE.search(text):
        ref_val = m_ref.group(1).strip()
        evidences.append(
            EvidenceItem(
                evidence_id=f"{prefix}-reference",
                source_type="pdf",
                source_ref=f"{filename}#Reference",
                claim=f"Reference du devis ({filename}): {ref_val}.",
                confidence=0.95,
                attributes={
                    "reference": ref_val,
                    "raw_span": m_ref.group(0).strip(),
                },
            )
        )

    if m_veh := _RE_VEHICLE.search(text):
        veh_val = m_veh.group(1).strip()
        evidences.append(
            EvidenceItem(
                evidence_id=f"{prefix}-vehicle",
                source_type="pdf",
                source_ref=f"{filename}#Vehicule",
                claim=f"Vehicule indique sur le devis ({filename}): {veh_val}.",
                confidence=0.95,
                attributes={
                    "vehicle": veh_val,
                    "raw_span": m_veh.group(0).strip(),
                },
            )
        )

    if not evidences:
        err = PipelineError(
            code=ErrorState.LOW_QUALITY,
            stage="document_extractor",
            message=f"No structured repair-estimate fields extracted from '{filename}'.",
            details={"path": attachment.path},
        )
        return ExtractionResult(
            status="low_quality",
            evidences=[],
            warnings=warnings + [err.message],
            errors=[err],
        )

    return ExtractionResult(status="ok", evidences=evidences, warnings=warnings)
