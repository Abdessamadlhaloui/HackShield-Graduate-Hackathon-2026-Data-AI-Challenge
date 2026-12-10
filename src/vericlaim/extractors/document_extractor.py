"""Deterministic extractor for .txt and .pdf repair estimate documents.

All document text is treated strictly as untrusted data.
"""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf  # PyMuPDF

from vericlaim.errors import ErrorState, PipelineError
from vericlaim.extractors.base import ExtractionResult
from vericlaim.extractors.normalize import parse_amount_value, parse_date_value
from vericlaim.schemas import AttachmentDescriptor, EvidenceItem

# TTC / Total / Amount-due labels (priority tier; horizontal whitespace only after ':')
_RE_TTC_LABEL = re.compile(
    r"(?im)^[ \t]*(?:montant\s+total\s+ttc|total\s+ttc|montant\s+ttc|grand\s+total|amount\s+due|net\s+[aà]\s+payer|total\s*\(eur\)|total)[ \t]*:[ \t]*([^\r\n]*)$"
)
# Pre-tax / HT / Subtotal labels (lower priority; must NOT be treated as TTC)
_RE_HT_LABEL = re.compile(
    r"(?im)^[ \t]*(?:montant\s+ht|total\s+ht|subtotal|sous-total|sous\s+total)[ \t]*:[ \t]*([^\r\n]*)$"
)
_RE_QUOTE_DATE = re.compile(
    r"(?im)^[ \t]*(?:date\s+du\s+devis|date\s+devis|date)[ \t]*:[ \t]*([^\r\n]*)$"
)
_RE_REFERENCE = re.compile(r"(?im)^[ \t]*(?:reference|référence|ref)[ \t]*:[ \t]*([^\r\n]*)$")
_RE_VEHICLE = re.compile(r"(?im)^[ \t]*(?:vehicule|véhicule|vehicle)[ \t]*:[ \t]*([^\r\n]*)$")
_RE_ZONES = re.compile(r"(?im)^[ \t]*(?:zone|zones)[ \t]*:[ \t]*([^\r\n]*)$")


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
    return text.replace("\r\n", "\n").replace("\r", "\n"), None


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
    return text.replace("\r\n", "\n").replace("\r", "\n"), None


def extract_document_evidences(
    attachment: AttachmentDescriptor,
    doc_index: int = 0,
) -> ExtractionResult:
    """Extract structured repair-estimate evidence from a .txt or .pdf attachment."""
    if attachment.status != "ok" or not attachment.resolved_path:
        return ExtractionResult(
            status="extraction_failed",
            warnings=[f"Skipped document '{attachment.path}' with status '{attachment.status}'."],
        )

    file_path = Path(attachment.resolved_path)
    if attachment.detected_modality == "pdf" or attachment.extension.lower() == ".pdf":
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
    errors: list[PipelineError] = []
    has_low_quality = False

    # 1. Amount extraction with TTC label priority and conflict/currency guards
    ttc_matches = list(_RE_TTC_LABEL.finditer(text))
    ht_matches = list(_RE_HT_LABEL.finditer(text))

    parsed_ttc: list[tuple[re.Match[str], Any]] = []
    for m in ttc_matches:
        parsed = parse_amount_value(m.group(1))
        if parsed is not None:
            parsed_ttc.append((m, parsed))
        else:
            has_low_quality = True
            warnings.append(f"Unparseable or empty total amount in '{filename}': '{m.group(0).strip()}'.")

    if parsed_ttc:
        eur_items = [(m, p) for m, p in parsed_ttc if p.currency == "EUR" and p.amount is not None]
        non_eur_items = [(m, p) for m, p in parsed_ttc if p.currency != "EUR"]

        for _, p in non_eur_items:
            has_low_quality = True
            warnings.extend(p.warnings)

        if eur_items:
            distinct_vals = {round(float(p.amount), 2) for _, p in eur_items}
            if len(distinct_vals) > 1:
                # Conflicting totals: emit both as separate low-confidence evidence items
                has_low_quality = True
                warnings.append(
                    f"Conflicting total amounts found in '{filename}': {sorted(distinct_vals)}."
                )
                for idx_c, (m, p) in enumerate(eur_items, start=1):
                    evidences.append(
                        EvidenceItem(
                            evidence_id=f"{prefix}-amount-{idx_c}",
                            source_type="pdf",
                            source_ref=f"{filename}#Montant total TTC#{idx_c}",
                            claim=f"Le devis ({filename}) contient un montant conflictuel #{idx_c}: {p.amount:.2f} EUR.",
                            confidence=0.45,
                            attributes={
                                "amount_eur": p.amount,
                                "currency": "EUR",
                                "conflicting": True,
                                "raw_span": m.group(0).strip(),
                            },
                        )
                    )
            else:
                m, p = eur_items[0]
                warnings.extend(p.warnings)
                if p.confidence < 0.70:
                    has_low_quality = True
                evidences.append(
                    EvidenceItem(
                        evidence_id=f"{prefix}-amount",
                        source_type="pdf",
                        source_ref=f"{filename}#Montant total TTC",
                        claim=f"Le devis de reparation ({filename}) indique un montant de {p.amount:.2f} EUR TTC.",
                        confidence=p.confidence,
                        attributes={
                            "amount_eur": p.amount,
                            "currency": "EUR",
                            "raw_span": m.group(0).strip(),
                        },
                    )
                )
    elif ht_matches:
        has_low_quality = True
        msg = f"only pre-tax amount found in '{filename}'; TTC total missing."
        warnings.append(msg)
        errors.append(
            PipelineError(
                code=ErrorState.LOW_QUALITY,
                stage="document_extractor",
                message=msg,
                details={"path": attachment.path},
            )
        )

    # 2. Quote date extraction (supports ISO, DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY, FR/EN months, ambiguous slash)
    if m_date := _RE_QUOTE_DATE.search(text):
        parsed_dt = parse_date_value(m_date.group(1))
        if parsed_dt is not None:
            warnings.extend(parsed_dt.warnings)
            if parsed_dt.ambiguous:
                has_low_quality = True
                evidences.append(
                    EvidenceItem(
                        evidence_id=f"{prefix}-date",
                        source_type="pdf",
                        source_ref=f"{filename}#Date du devis",
                        claim=f"La date du devis ({filename}) est ambigue ('{m_date.group(1).strip()}').",
                        confidence=parsed_dt.confidence,
                        attributes={
                            "ambiguous_date": m_date.group(1).strip(),
                            "raw_span": m_date.group(0).strip(),
                        },
                    )
                )
            elif parsed_dt.iso_date is not None:
                evidences.append(
                    EvidenceItem(
                        evidence_id=f"{prefix}-date",
                        source_type="pdf",
                        source_ref=f"{filename}#Date du devis",
                        claim=f"Le devis ({filename}) est date du {parsed_dt.iso_date}.",
                        confidence=parsed_dt.confidence,
                        attributes={
                            "quote_date": parsed_dt.iso_date,
                            "raw_span": m_date.group(0).strip(),
                        },
                    )
                )
        else:
            warnings.append(f"Unrecognized quote date format in '{filename}': '{m_date.group(1).strip()}'.")

    # 3. Zones, Reference, Vehicle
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
                    attributes={"zones": zones, "raw_span": m_zones.group(0).strip()},
                )
            )

    if m_ref := _RE_REFERENCE.search(text):
        ref_val = m_ref.group(1).strip()
        if ref_val:
            evidences.append(
                EvidenceItem(
                    evidence_id=f"{prefix}-reference",
                    source_type="pdf",
                    source_ref=f"{filename}#Reference",
                    claim=f"Reference du devis ({filename}): {ref_val}.",
                    confidence=0.95,
                    attributes={"reference": ref_val, "raw_span": m_ref.group(0).strip()},
                )
            )

    if m_veh := _RE_VEHICLE.search(text):
        veh_val = m_veh.group(1).strip()
        if veh_val:
            evidences.append(
                EvidenceItem(
                    evidence_id=f"{prefix}-vehicle",
                    source_type="pdf",
                    source_ref=f"{filename}#Vehicule",
                    claim=f"Vehicule indique sur le devis ({filename}): {veh_val}.",
                    confidence=0.95,
                    attributes={"vehicle": veh_val, "raw_span": m_veh.group(0).strip()},
                )
            )

    if not evidences:
        err = PipelineError(
            code=ErrorState.LOW_QUALITY,
            stage="document_extractor",
            message=warnings[-1] if warnings else f"No structured repair-estimate fields extracted from '{filename}'.",
            details={"path": attachment.path},
        )
        if err not in errors:
            errors.append(err)
        return ExtractionResult(
            status="low_quality",
            evidences=[],
            warnings=warnings,
            errors=errors,
        )

    final_status = "low_quality" if has_low_quality else "ok"
    return ExtractionResult(status=final_status, evidences=evidences, warnings=warnings, errors=errors)
