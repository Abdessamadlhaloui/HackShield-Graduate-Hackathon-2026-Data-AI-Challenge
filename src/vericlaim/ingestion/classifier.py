"""Modality classification by real file extension and magic-byte/content sniffing."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

Modality = Literal["image", "pdf", "text", "audio", "unknown"]

EXTENSION_MODALITY_MAP: dict[str, Modality] = {
    ".txt": "text",
    ".md": "text",
    ".pdf": "pdf",
    ".svg": "image",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
    ".wav": "audio",
    ".mp3": "audio",
}

ALLOWED_EXTENSIONS: frozenset[str] = frozenset(EXTENSION_MODALITY_MAP.keys())


def sniff_magic_bytes(file_path: Path) -> Modality | None:
    """Inspect leading bytes/text of an existing file to infer true modality."""
    try:
        with file_path.open("rb") as fh:
            head = fh.read(512)
    except OSError:
        return None

    if not head:
        return None
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image"
    if head.startswith(b"\xff\xd8\xff"):
        return "image"
    if head.startswith(b"RIFF") and b"WAVE" in head[:16]:
        return "audio"
    if head.startswith(b"ID3") or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio"

    # Check UTF-8 text / SVG XML
    try:
        text_head = head.decode("utf-8", errors="strict").lstrip().lower()
    except UnicodeDecodeError:
        return None

    if text_head.startswith("<svg") or (
        text_head.startswith("<?xml") and "<svg" in text_head
    ):
        return "image"
    return "text"


def classify_attachment(
    path_str: str,
    resolved_path: Path | None = None,
    declared_type: str | None = None,
) -> tuple[Modality, str, list[str]]:
    """Classify attachment modality using real extension + content sniffing.

    Returns (detected_modality, extension_lower, warnings).
    Never trusts declared_type alone (e.g. repair-estimate.txt tagged as 'pdf').
    """
    ext = Path(path_str).suffix.lower()
    ext_modality: Modality = EXTENSION_MODALITY_MAP.get(ext, "unknown")
    sniffed: Modality | None = None
    warnings: list[str] = []

    if resolved_path is not None and resolved_path.is_file():
        sniffed = sniff_magic_bytes(resolved_path)

    if sniffed is not None and ext_modality != "unknown" and sniffed != ext_modality:
        warnings.append(
            f"Extension '{ext}' ({ext_modality}) differs from content sniffing ({sniffed})."
        )
        detected: Modality = sniffed
    elif sniffed is not None and ext_modality == "unknown":
        detected = sniffed
    else:
        detected = ext_modality

    if declared_type:
        norm_declared = declared_type.strip().lower()
        if detected != "unknown" and norm_declared != detected:
            warnings.append(
                f"Declared type '{declared_type}' differs from detected modality '{detected}' for '{Path(path_str).name}'."
            )

    return detected, ext, warnings
