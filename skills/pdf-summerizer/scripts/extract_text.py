"""
PDF Text Extractor - Enhanced with OCR Fallback
------------------------------------------------
Tries fast text extraction first; falls back to OCR for scanned PDFs.
"""

import argparse
import json
import os
import sys

try:
    from pypdf import PdfReader
except ImportError:
    print("❌ Missing: pypdf. Install: pip install pypdf", file=sys.stderr)
    sys.exit(1)


def extract_pdf_text(file_path: str, auto_ocr: bool = True) -> dict:
    """
    Extract text from PDF with automatic OCR fallback for scanned PDFs.

    Args:
        file_path: Path to PDF
        auto_ocr: If True, automatically use OCR when text extraction fails
    """
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    if not file_path.lower().endswith(".pdf"):
        raise ValueError(f"Not a PDF file: {file_path}")

    reader = PdfReader(file_path)

    if reader.is_encrypted:
        raise PermissionError("PDF is encrypted. Decrypt before processing.")

    pages_text = []
    full_text = []

    for i, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        pages_text.append({"page": i, "text": text.strip()})
        full_text.append(text)

    combined = "\n\n".join(full_text).strip()
    word_count = len(combined.split())
    is_scanned = word_count < 20 and len(reader.pages) > 0

    # Auto-OCR fallback
    if is_scanned and auto_ocr:
        print("⚠️  Detected scanned PDF. Falling back to OCR...\n", file=sys.stderr)
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from ocr_extractor import ocr_extract_pdf
            return ocr_extract_pdf(file_path)
        except Exception as e:
            print(f"⚠️  OCR fallback failed: {e}\n", file=sys.stderr)
            # Return original empty result with warning

    return {
        "filename": os.path.basename(file_path),
        "page_count": len(reader.pages),
        "word_count": word_count,
        "is_likely_scanned": is_scanned,
        "extraction_method": "pypdf",
        "full_text": combined,
        "pages": pages_text,
    }


def main():
    parser = argparse.ArgumentParser(description="Extract text from PDF.")
    parser.add_argument("--file", required=True)
    parser.add_argument("--no-ocr", action="store_true", help="Disable OCR fallback")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        result = extract_pdf_text(args.file, auto_ocr=not args.no_ocr)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"📄 {result['filename']} | 📑 {result['page_count']} pages | "
                  f"📝 {result['word_count']} words | 🔧 {result['extraction_method']}")
            print(f"\n--- TEXT ---\n{result['full_text']}")
    except Exception as e:
        print(f"❌ {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()