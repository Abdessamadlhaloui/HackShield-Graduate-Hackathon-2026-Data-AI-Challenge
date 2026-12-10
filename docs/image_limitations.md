# Image Extractor Limitations (`src/vericlaim/extractors/image_extractor.py`)

*(Note: Optional vision observer F5 was not implemented.)*

## What Is Recognized
1. **Synthetic SVG Diagrams (`.svg`):** Safely parses XML `<title>`, `<desc>`, `<text>`, and damage-colored shapes after rejecting `<!DOCTYPE>` and `<!ENTITY>` declarations. Always labeled `"synthetic SVG parsing (not computer vision)"`.
2. **Raster Images (`.png`, `.jpg`, `.jpeg`, `.webp`):** Validates file integrity, format, and pixel dimensions (`width`, `height`) using Pillow. Always returns `observation = "uncertain"`, `damaged = "uncertain"`, and `ErrorState.NEEDS_HUMAN_REVIEW`.

## What Is NOT Recognized
- Real-world vehicle damage severity, repair cost, or hidden structural damage on photographs;
- Incident date or time;
- Accident cause (collision vs. mechanical failure);
- Driver fault or liability;
- Fraudulent intent;
- Damage from EXIF/file metadata (explicitly prohibited).
