"""Deterministic image extractor for synthetic SVG diagrams and raster images.

- SVG files are parsed safely (DOCTYPE/ENTITY declarations rejected) and labeled
  explicitly as "synthetic SVG parsing (not computer vision)".
- Raster images (PNG/JPEG/WEBP) are validated with Pillow for format, dimensions,
  and readability. Without a vision model, damage is always "uncertain" and
  requires human review. EXIF/metadata is never used as damage recognition.
- Images never infer incident date, cause, fault, or fraud.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from vericlaim.errors import ErrorState, PipelineError
from vericlaim.extractors.base import ExtractionResult, slugify_id
from vericlaim.schemas import AttachmentDescriptor, EvidenceItem

SVG_METHOD = "synthetic SVG parsing (not computer vision)"
RASTER_METHOD = "raster validation only (no computer vision model)"

_SUPPORTED_IMAGE_EXTS = frozenset({".svg", ".png", ".jpg", ".jpeg", ".webp"})
_UNSAFE_XML_PATTERN = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_DAMAGE_COLOR_TOKENS = ("#dc4b4b", "#a82222", "red")
_MIN_RECOMMENDED_DIM = 64


def _image_evidence_id(path_str: str, image_index: int) -> str:
    stem = Path(path_str).stem.lower()
    if stem.startswith("damage-"):
        stem = stem[len("damage-") :]
    slug = slugify_id(stem)
    if image_index > 0:
        return f"ev-image-{slug}-{image_index + 1}" if slug == "image" else f"ev-image-{slug}"
    return f"ev-image-{slug}"


def _extract_svg(attachment: AttachmentDescriptor, file_path: Path, image_index: int) -> ExtractionResult:
    try:
        raw_text = file_path.read_text(encoding="utf-8", errors="strict")
    except (OSError, UnicodeDecodeError) as exc:
        err = PipelineError(
            code=ErrorState.EXTRACTION_FAILED,
            stage="image_extractor",
            message=f"Failed to read SVG '{file_path.name}': {exc}",
            details={"path": attachment.path},
        )
        return ExtractionResult(status="extraction_failed", errors=[err], warnings=[err.message])

    if not raw_text.strip():
        err = PipelineError(
            code=ErrorState.LOW_QUALITY,
            stage="image_extractor",
            message=f"SVG file '{file_path.name}' is empty.",
            details={"path": attachment.path},
        )
        return ExtractionResult(status="low_quality", errors=[err], warnings=[err.message])

    if _UNSAFE_XML_PATTERN.search(raw_text):
        err = PipelineError(
            code=ErrorState.EXTRACTION_FAILED,
            stage="image_extractor",
            message=f"Unsafe SVG rejected '{file_path.name}': DOCTYPE/ENTITY declarations are forbidden.",
            details={"path": attachment.path},
        )
        return ExtractionResult(status="extraction_failed", errors=[err], warnings=[err.message])

    try:
        root = ET.fromstring(raw_text)
    except ET.ParseError as exc:
        err = PipelineError(
            code=ErrorState.EXTRACTION_FAILED,
            stage="image_extractor",
            message=f"Malformed SVG XML '{file_path.name}': {exc}",
            details={"path": attachment.path},
        )
        return ExtractionResult(status="extraction_failed", errors=[err], warnings=[err.message])

    tag_lower = root.tag.lower()
    if not (tag_lower == "svg" or tag_lower.endswith("}svg")):
        err = PipelineError(
            code=ErrorState.EXTRACTION_FAILED,
            stage="image_extractor",
            message=f"Root element of '{file_path.name}' is not <svg>.",
            details={"path": attachment.path},
        )
        return ExtractionResult(status="extraction_failed", errors=[err], warnings=[err.message])

    titles: list[str] = []
    descs: list[str] = []
    texts: list[str] = []
    has_damage_shape = False

    for elem in root.iter():
        local_name = elem.tag.split("}")[-1].lower()
        content = "".join(elem.itertext()).strip()
        if local_name == "title" and content:
            titles.append(content)
        elif local_name == "desc" and content:
            descs.append(content)
        elif local_name == "text" and content:
            texts.append(content)

        if local_name in {"path", "rect", "circle", "polygon", "ellipse"}:
            fill = (elem.attrib.get("fill") or "").lower()
            stroke = (elem.attrib.get("stroke") or "").lower()
            if any(tok in fill or tok in stroke for tok in _DAMAGE_COLOR_TOKENS):
                has_damage_shape = True

    combined_text = " ".join(titles + descs + texts)
    combined_lower = combined_text.lower()

    no_damage_phrase = any(
        phrase in combined_lower
        for phrase in ("aucun dommage", "sans dommage", "carrosserie intacte", "pare-chocs intact")
    )

    if no_damage_phrase and not has_damage_shape:
        damaged: bool | str = False
    elif has_damage_shape or ("dommage" in combined_lower and not no_damage_phrase):
        damaged = True
    else:
        damaged = False

    # Infer zone from text/labels without inventing unsupported zones.
    zone = "non_specifie"
    if m_zone := re.search(r"zone\s+a\s+analyser\s*:\s*([^\n]+)", combined_text, re.IGNORECASE):
        zone = m_zone.group(1).strip()
    elif "portiere avant gauche" in combined_lower:
        zone = "portiere avant gauche"
    elif "pare-chocs avant" in combined_lower or "vue avant" in combined_lower:
        zone = "pare-chocs avant"
    elif "arriere" in combined_lower:
        zone = "arriere"

    if damaged is True:
        claim_msg = f"L'image synthetique ({file_path.name}) indique un dommage sur la zone '{zone}'."
        confidence = 0.88
    else:
        claim_msg = f"L'image synthetique ({file_path.name}) ne montre pas de dommage notable sur la zone '{zone}'."
        confidence = 0.86

    ev_id = _image_evidence_id(attachment.path, image_index)
    limitations = (
        "Synthetic SVG XML parsing only; not real computer vision. "
        "Cannot determine incident date, cause, fault, repair cost, or fraud."
    )

    evidence = EvidenceItem(
        evidence_id=ev_id,
        source_type="image",
        source_ref=attachment.path,
        claim=claim_msg,
        confidence=confidence,
        attributes={
            "zone": zone,
            "damaged": damaged,
            "method": SVG_METHOD,
            "quality": "synthetic_vector",
            "limitations": limitations,
        },
    )
    return ExtractionResult(status="ok", evidences=[evidence], warnings=list(attachment.warnings))


def _extract_raster(attachment: AttachmentDescriptor, file_path: Path, image_index: int) -> ExtractionResult:
    try:
        with Image.open(file_path) as img:
            img.verify()
        with Image.open(file_path) as img:
            img.load()
            width, height = img.size
            fmt = (img.format or "").upper()
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        err = PipelineError(
            code=ErrorState.EXTRACTION_FAILED,
            stage="image_extractor",
            message=f"Corrupt or unreadable raster image '{file_path.name}': {exc}",
            details={"path": attachment.path},
        )
        return ExtractionResult(status="extraction_failed", errors=[err], warnings=[err.message])

    is_small = width < _MIN_RECOMMENDED_DIM or height < _MIN_RECOMMENDED_DIM
    quality = "low_resolution" if is_small else "readable_no_cv_model"
    limitations = (
        "No computer vision damage model configured; raster image validated for format and "
        "dimensions only. Damage cannot be determined automatically and requires human review."
    )

    ev_id = _image_evidence_id(attachment.path, image_index)
    evidence = EvidenceItem(
        evidence_id=ev_id,
        source_type="image",
        source_ref=attachment.path,
        claim=(
            f"Image raster ({file_path.name}, {fmt} {width}x{height}) lisible, "
            "mais evaluation des dommages incertaine sans modele de vision (revue humaine requise)."
        ),
        confidence=0.35 if is_small else 0.45,
        attributes={
            "zone": "uncertain",
            "damaged": "uncertain",
            "observation": "uncertain",
            "readable": True,
            "format": fmt,
            "width": width,
            "height": height,
            "method": RASTER_METHOD,
            "quality": quality,
            "limitations": limitations,
        },
    )

    review_err = PipelineError(
        code=ErrorState.NEEDS_HUMAN_REVIEW,
        stage="image_extractor",
        message=f"Raster image '{file_path.name}' requires human review (observation='uncertain').",
        details={"path": attachment.path, "width": width, "height": height, "quality": quality},
    )
    return ExtractionResult(
        status="low_quality",
        evidences=[evidence],
        warnings=list(attachment.warnings) + [review_err.message],
        errors=[review_err],
    )


def extract_image_evidences(
    attachment: AttachmentDescriptor,
    image_index: int = 0,
) -> ExtractionResult:
    """Extract structured image evidence from an SVG or raster image attachment."""
    if attachment.status != "ok" or not attachment.resolved_path:
        return ExtractionResult(
            status="extraction_failed",
            warnings=[f"Skipped image '{attachment.path}' with status '{attachment.status}'."],
        )

    ext = attachment.extension.lower()
    if ext not in _SUPPORTED_IMAGE_EXTS:
        err = PipelineError(
            code=ErrorState.UNSUPPORTED_TYPE,
            stage="image_extractor",
            message=f"Unsupported image extension '{ext}' for '{attachment.path}'.",
            details={"path": attachment.path, "extension": ext},
        )
        return ExtractionResult(status="extraction_failed", errors=[err], warnings=[err.message])

    file_path = Path(attachment.resolved_path)
    if ext == ".svg":
        return _extract_svg(attachment, file_path, image_index)
    return _extract_raster(attachment, file_path, image_index)
