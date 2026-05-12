"""
OCR Extractor - Handles Scanned PDFs
-------------------------------------
Uses Tesseract OCR to extract text from image-based PDFs.

Based on current best practices: For production use, consider
layout-aware tools like Docling or Marker for better table/structure handling.
"""

import os
import sys


def check_ocr_dependencies():
    """Verify OCR tools are available."""
    missing = []
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        missing.append("pytesseract")
    try:
        import pdf2image  # noqa: F401
    except ImportError:
        missing.append("pdf2image")

    if missing:
        return False, missing
    return True, []


def ocr_extract_pdf(file_path: str, dpi: int = 300, language: str = "eng") -> dict:
    """
    Extract text from a scanned PDF using Tesseract OCR.

    Args:
        file_path: Path to PDF
        dpi: Image resolution (higher = better OCR but slower)
        language: Tesseract language code (eng, fra, deu, spa, etc.)

    Returns:
        Dictionary with extracted text per page
    """
    available, missing = check_ocr_dependencies()
    if not available:
        raise ImportError(
            f"Missing OCR dependencies: {', '.join(missing)}. "
            f"Install: pip install pytesseract pdf2image Pillow"
        )

    import pytesseract
    from pdf2image import convert_from_path

    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    print(f"🔍 OCR processing started (DPI={dpi}, language={language})...")
    print("   This may take 1-3 seconds per page.\n")

    try:
        # Convert PDF pages to images
        images = convert_from_path(file_path, dpi=dpi)
    except Exception as e:
        raise RuntimeError(
            f"PDF-to-image conversion failed. Is Poppler installed? Error: {e}"
        )

    pages_text = []
    full_text = []

    for i, image in enumerate(images, start=1):
        print(f"   📄 OCR page {i}/{len(images)}...")
        try:
            text = pytesseract.image_to_string(image, lang=language)
        except pytesseract.TesseractNotFoundError:
            raise RuntimeError(
                "Tesseract not found. Please install:\n"
                "  Mac:    brew install tesseract\n"
                "  Linux:  sudo apt-get install tesseract-ocr\n"
                "  Windows: https://github.com/UB-Mannheim/tesseract/wiki"
            )

        text = text.strip()
        pages_text.append({"page": i, "text": text})
        full_text.append(text)

    combined = "\n\n".join(full_text).strip()

    print(f"\n✅ OCR complete! Extracted {len(combined.split())} words.\n")

    return {
        "filename": os.path.basename(file_path),
        "page_count": len(images),
        "word_count": len(combined.split()),
        "is_likely_scanned": False,  # We just OCR'd it
        "extraction_method": "ocr",
        "full_text": combined,
        "pages": pages_text,
    }


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="OCR a scanned PDF.")
    parser.add_argument("--file", required=True)
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--language", default="eng")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        result = ocr_extract_pdf(args.file, args.dpi, args.language)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(result["full_text"])
    except Exception as e:
        print(f"❌ {e}", file=sys.stderr)
        sys.exit(1)