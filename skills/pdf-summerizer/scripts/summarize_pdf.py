"""
PDF Summarizer - Master Orchestrator (v2.0)
--------------------------------------------
Intelligently routes PDFs through the optimal pipeline:
- Small PDFs → Native Claude API (best quality)
- Medium PDFs → Extract + LLM
- Large PDFs → Extract + Chunk + Map-Reduce
- Scanned PDFs → OCR + LLM
- No API key → Heuristic fallback
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_text import extract_pdf_text
from chunker import chunk_text, count_tokens, get_tokenizer


# Thresholds for pipeline routing
NATIVE_PDF_MAX_PAGES = 100
NATIVE_PDF_MAX_MB = 32
DIRECT_TEXT_MAX_TOKENS = 50000  # Claude can handle much more, but cost-efficient


def get_cache_path(file_path: str, format_name: str) -> Path:
    """Generate cache file path based on PDF hash + format."""
    cache_dir = Path(__file__).parent.parent / "cache"
    cache_dir.mkdir(exist_ok=True)

    with open(file_path, "rb") as f:
        file_hash = hashlib.md5(f.read()).hexdigest()[:12]

    return cache_dir / f"{file_hash}_{format_name}.txt"


def load_template(format_name: str) -> str:
    """Load template file for given format."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    templates_dir = os.path.join(script_dir, "..", "templates")

    template_map = {
        "brief": "brief.txt",
        "detailed": "detailed.txt",
        "bullets": "bullet_points.txt",
        "qa": "qa.txt",
    }

    template_path = os.path.join(templates_dir, template_map.get(format_name, "brief.txt"))
    with open(template_path, "r", encoding="utf-8") as f:
        return f.read()


def heuristic_summary(text: str, format_name: str) -> str:
    """Fallback when no API key available."""
    import re
    text = re.sub(r"\s+", " ", text)
    sentences = re.split(r"(?<=[.!?])\s+", text)
    sentences = [s.strip() for s in sentences if len(s.strip()) > 15]

    if not sentences:
        return "[No content extractable]"

    if format_name == "bullets":
        step = max(1, len(sentences) // 7)
        return "\n".join(f"• {s}" for s in sentences[::step][:7])
    elif format_name == "detailed":
        return (
            f"## Overview\n{' '.join(sentences[:3])}\n\n"
            f"## Key Topics\n{' '.join(sentences[len(sentences)//2:len(sentences)//2 + 3])}\n\n"
            f"## Conclusions\n{' '.join(sentences[-3:])}"
        )
    return " ".join(sentences[:3])


def has_api_key() -> bool:
    """Check if Claude API key is available."""
    try:
        from dotenv import load_dotenv
        env_path = Path(__file__).parent.parent / ".env"
        if env_path.exists():
            load_dotenv(env_path)
    except ImportError:
        pass
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def generate_summary(
    file_path: str,
    format_name: str = "brief",
    use_llm: bool = True,
    use_cache: bool = True,
    force_strategy: str = None,
) -> dict:
    """
    Master summarization pipeline.

    Strategies (auto-selected unless force_strategy set):
    - "native": Send PDF directly to Claude (best quality, small PDFs)
    - "text": Extract text + send to Claude
    - "chunked": Extract + chunk + map-reduce (huge PDFs)
    - "heuristic": Local fallback (no API)
    """
    # Check cache
    if use_cache:
        cache_path = get_cache_path(file_path, format_name)
        if cache_path.exists():
            print(f"💾 Using cached summary: {cache_path.name}\n")
            return {
                "summary": cache_path.read_text(encoding="utf-8"),
                "strategy": "cache",
                "cached": True,
            }

    file_size_mb = os.path.getsize(file_path) / (1024 * 1024)
    print(f"📊 File size: {file_size_mb:.2f} MB\n")

    # Determine strategy
    api_available = use_llm and has_api_key()

    if not api_available:
        print("⚠️  No API key found. Using heuristic fallback.\n")
        strategy = "heuristic"
    elif force_strategy:
        strategy = force_strategy
    elif file_size_mb < NATIVE_PDF_MAX_MB:
        # Quick page check
        from pypdf import PdfReader
        try:
            page_count = len(PdfReader(file_path).pages)
            if page_count <= NATIVE_PDF_MAX_PAGES:
                strategy = "native"
            else:
                strategy = "chunked"
        except Exception:
            strategy = "text"
    else:
        strategy = "chunked"

    print(f"🎯 Strategy selected: {strategy.upper()}\n")

    # Execute strategy
    summary_body = ""
    metadata = {"strategy": strategy, "cached": False}

    if strategy == "native":
        from llm_summarizer import summarize_with_native_pdf
        summary_body = summarize_with_native_pdf(file_path, format_name)
        # Get metadata from quick extract
        from pypdf import PdfReader
        reader = PdfReader(file_path)
        metadata.update({
            "page_count": len(reader.pages),
            "word_count": "N/A (native PDF mode)",
            "filename": os.path.basename(file_path),
        })

    elif strategy in ("text", "chunked"):
        # Extract first
        extracted = extract_pdf_text(file_path)
        metadata.update({
            "page_count": extracted["page_count"],
            "word_count": extracted["word_count"],
            "filename": extracted["filename"],
        })

        if extracted["is_likely_scanned"]:
            return {
                "summary": (
                    f"⚠️  This PDF appears to be scanned and OCR is unavailable.\n"
                    f"   Install OCR: pip install pytesseract pdf2image\n"
                    f"   And system: brew install tesseract poppler"
                ),
                "strategy": "ocr_needed",
                "cached": False,
            }

        from llm_summarizer import summarize_text, summarize_chunks_map_reduce

        if strategy == "chunked":
            print(f"✂️  Chunking large document...\n")
            chunks = chunk_text(extracted["full_text"], target_tokens=800, overlap_tokens=100)
            print(f"📦 Created {len(chunks)} chunks\n")
            summary_body = summarize_chunks_map_reduce(chunks, format_name)
            metadata["chunk_count"] = len(chunks)
        else:
            # Check if text is too large
            tokenizer = get_tokenizer()
            tokens = count_tokens(extracted["full_text"], tokenizer)
            if tokens > DIRECT_TEXT_MAX_TOKENS:
                print(f"📊 Text is {tokens} tokens — switching to chunked mode\n")
                chunks = chunk_text(extracted["full_text"], target_tokens=800)
                summary_body = summarize_chunks_map_reduce(chunks, format_name)
                metadata["chunk_count"] = len(chunks)
                metadata["strategy"] = "chunked"
            else:
                summary_body = summarize_text(extracted["full_text"], format_name)

    else:  # heuristic
        extracted = extract_pdf_text(file_path)
        summary_body = heuristic_summary(extracted["full_text"], format_name)
        metadata.update({
            "page_count": extracted["page_count"],
            "word_count": extracted["word_count"],
            "filename": extracted["filename"],
        })

    # Apply template
    template = load_template(format_name)
    final_output = (
        template
        .replace("{{FILENAME}}", str(metadata.get("filename", "document.pdf")))
        .replace("{{PAGE_COUNT}}", str(metadata.get("page_count", "?")))
        .replace("{{WORD_COUNT}}", str(metadata.get("word_count", "?")))
        .replace("{{SUMMARY}}", summary_body)
    )

    # Cache the result
    if use_cache and strategy != "heuristic":
        cache_path = get_cache_path(file_path, format_name)
        cache_path.write_text(final_output, encoding="utf-8")
        print(f"\n💾 Cached to: {cache_path.name}")

    return {"summary": final_output, **metadata}


def main():
    parser = argparse.ArgumentParser(description="Enhanced PDF Summarizer v2.0")
    parser.add_argument("--file", required=True, help="Path to PDF")
    parser.add_argument("--format", default="brief",
                        choices=["brief", "detailed", "bullets", "qa"])
    parser.add_argument("--no-llm", action="store_true",
                        help="Disable LLM (use heuristic only)")
    parser.add_argument("--no-cache", action="store_true",
                        help="Disable caching")
    parser.add_argument("--strategy", choices=["native", "text", "chunked", "heuristic"],
                        help="Force a specific strategy")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    args = parser.parse_args()

    try:
        result = generate_summary(
            args.file,
            args.format,
            use_llm=not args.no_llm,
            use_cache=not args.no_cache,
            force_strategy=args.strategy,
        )

        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print("\n" + "=" * 60)
            print(result["summary"])
            print("=" * 60)
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()