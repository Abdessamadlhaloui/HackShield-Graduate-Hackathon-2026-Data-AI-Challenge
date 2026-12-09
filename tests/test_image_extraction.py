"""Tests for SVG and Pillow raster image extraction."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from vericlaim.errors import ErrorState
from vericlaim.extractors.image_extractor import SVG_METHOD, extract_image_evidences
from vericlaim.ingestion.loader import load_claim
from vericlaim.schemas import AttachmentDescriptor


def test_sample_claim_svg_images_extracted_accurately(sample_claim_dir: Path) -> None:
    claim, _, errors = load_claim(sample_claim_dir / "claim.json")
    assert errors == []
    assert claim is not None

    img_atts = [a for a in claim.attachments if a.detected_modality == "image"]
    assert len(img_atts) == 3

    results = [extract_image_evidences(att, idx) for idx, att in enumerate(img_atts)]
    assert all(r.status == "ok" for r in results)

    by_id = {r.evidences[0].evidence_id: r.evidences[0] for r in results}

    left = by_id["ev-image-left-side"]
    assert left.attributes["damaged"] is True
    assert left.attributes["zone"] == "portiere avant gauche"
    assert left.attributes["method"] == SVG_METHOD
    assert left.source_ref == "damage-left-side.svg"

    front = by_id["ev-image-front-bumper"]
    assert front.attributes["damaged"] is False
    assert front.attributes["method"] == SVG_METHOD

    rear = by_id["ev-image-rear-view"]
    assert rear.attributes["damaged"] is False
    assert rear.attributes["method"] == SVG_METHOD


def test_tiny_png_returns_readable_and_uncertain_with_human_review(tmp_path: Path) -> None:
    tiny_png = tmp_path / "tiny.png"
    img = Image.new("RGB", (16, 16), color=(120, 140, 160))
    img.save(tiny_png)

    res = extract_image_evidences(
        AttachmentDescriptor(
            path="tiny.png",
            resolved_path=str(tiny_png),
            detected_modality="image",
            extension=".png",
            exists=True,
            readable=True,
            status="ok",
        )
    )
    assert res.status == "low_quality"
    assert len(res.evidences) == 1
    ev = res.evidences[0]
    assert ev.attributes["readable"] is True
    assert ev.attributes["observation"] == "uncertain"
    assert ev.attributes["damaged"] == "uncertain"
    assert ev.attributes["width"] == 16
    assert ev.attributes["height"] == 16
    assert any(e.code == ErrorState.NEEDS_HUMAN_REVIEW for e in res.errors)


def test_garbage_bytes_with_png_extension_fails_explicitly(tmp_path: Path) -> None:
    bad_png = tmp_path / "corrupt.png"
    bad_png.write_bytes(b"not-actually-a-png-file-at-all")

    res = extract_image_evidences(
        AttachmentDescriptor(
            path="corrupt.png",
            resolved_path=str(bad_png),
            detected_modality="image",
            extension=".png",
            exists=True,
            readable=True,
            status="ok",
        )
    )
    assert res.status == "extraction_failed"
    assert res.evidences == []
    assert any(e.code == ErrorState.EXTRACTION_FAILED for e in res.errors)


def test_svg_with_doctype_entity_bomb_is_rejected_safely(tmp_path: Path) -> None:
    bomb_svg = tmp_path / "bomb.svg"
    bomb_svg.write_text(
        '<?xml version="1.0"?>\n'
        '<!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;">]>\n'
        '<svg xmlns="http://www.w3.org/2000/svg"><text>&lol2;</text></svg>',
        encoding="utf-8",
    )

    res = extract_image_evidences(
        AttachmentDescriptor(
            path="bomb.svg",
            resolved_path=str(bomb_svg),
            detected_modality="image",
            extension=".svg",
            exists=True,
            readable=True,
            status="ok",
        )
    )
    assert res.status == "extraction_failed"
    assert res.evidences == []
    assert any(
        e.code == ErrorState.EXTRACTION_FAILED and "DOCTYPE" in e.message
        for e in res.errors
    )
