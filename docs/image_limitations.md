# Image Extractor Limitations (`src/vericlaim/extractors/image_extractor.py`)

## Scope of Current Implementation

1. **Synthetic SVG Parsing Only (`synthetic SVG parsing (not computer vision)`)**
   - For `.svg` files (such as `data/sample-claim/damage-*.svg`), the extractor safely parses XML (`<title>`, `<desc>`, `<text>`, and shape fill/stroke colors) after rejecting `<!DOCTYPE>` and `<!ENTITY>` declarations.
   - This is deterministic XML inspection of synthetic illustrations—**not** real computer vision or general object/damage detection.

2. **Raster Image Validation Only (`raster validation only (no computer vision model)`)**
   - For `.png`, `.jpg`, `.jpeg`, and `.webp` files, Pillow verifies file integrity, format, and pixel dimensions (`width`, `height`).
   - Because no vision damage model is configured in the offline deterministic core, raster images always return `observation = "uncertain"` and `damaged = "uncertain"`, and emit `needs_human_review` (or `low_resolution` when below `64x64` px).
   - EXIF/file metadata is **never** treated as damage recognition.

## What the Image Module Cannot Determine

The image extractor **cannot** infer or verify:
- Real-world vehicle damage severity, repair cost, or hidden structural damage from photographs;
- Incident date or time of occurrence;
- Cause of the accident (e.g., collision vs. mechanical failure);
- Driver fault or legal liability;
- Fraudulent intent or staged damage.
