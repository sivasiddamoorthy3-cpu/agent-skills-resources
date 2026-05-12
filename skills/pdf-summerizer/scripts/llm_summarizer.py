"""
LLM Summarizer - Claude API Integration
----------------------------------------
Uses Anthropic Claude API for high-quality summarization.
Supports map-reduce pattern for huge documents.

Based on current best practices:
- Native PDF support via base64 (Claude can read PDFs directly)
- Map-reduce for documents exceeding context window
- Structured outputs via clear prompting
"""

import os
import sys
import base64
from pathlib import Path


def check_anthropic():
    """Verify Anthropic SDK and API key are configured."""
    try:
        import anthropic  # noqa: F401
    except ImportError:
        raise ImportError(
            "anthropic SDK not installed. Run: pip install anthropic"
        )

    # Try loading .env file
    try:
        from dotenv import load_dotenv
        env_path = Path(__file__).parent.parent / ".env"
        if env_path.exists():
            load_dotenv(env_path)
    except ImportError:
        pass

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError(
            "ANTHROPIC_API_KEY not set. Add it to your .env file or environment.\n"
            "Get your key at: https://console.anthropic.com/"
        )
    return api_key


def get_format_prompt(format_name: str) -> str:
    """Get the prompt instruction for a given format."""
    prompts = {
        "brief": (
            "Provide a brief summary in 3-5 sentences. Focus on the main thesis "
            "and most important conclusions. No bullet points."
        ),
        "detailed": (
            "Provide a detailed summary with the following structure:\n"
            "## Overview (2-3 sentences)\n"
            "## Key Topics (3-5 main themes with explanations)\n"
            "## Conclusions (key takeaways)\n"
            "Use markdown formatting."
        ),
        "bullets": (
            "Provide a summary as 5-10 bullet points. Each bullet should be "
            "concise (1-2 sentences) and capture a distinct key point. "
            "Start each with •"
        ),
        "qa": (
            "Generate 5-8 question-and-answer pairs that capture the most "
            "important content. Format as:\n"
            "**Q: [Question]**\nA: [Answer]\n\n"
        ),
    }
    return prompts.get(format_name.lower(), prompts["brief"])


def summarize_with_native_pdf(file_path: str, format_name: str, model: str = None) -> str:
    """
    Use Claude's native PDF support — sends PDF directly via base64.
    Best for PDFs under 32MB and 100 pages.
    """
    api_key = check_anthropic()
    import anthropic

    model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")
    client = anthropic.Anthropic(api_key=api_key)

    # Encode PDF as base64
    with open(file_path, "rb") as f:
        pdf_data = base64.standard_b64encode(f.read()).decode("utf-8")

    instruction = get_format_prompt(format_name)

    print(f"🤖 Calling Claude ({model}) with native PDF support...\n")

    message = client.messages.create(
        model=model,
        max_tokens=2048,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": "application/pdf",
                            "data": pdf_data,
                        },
                    },
                    {
                        "type": "text",
                        "text": f"Please summarize this PDF document.\n\n{instruction}",
                    },
                ],
            }
        ],
    )

    return message.content[0].text


def summarize_chunks_map_reduce(chunks: list, format_name: str, model: str = None) -> str:
    """
    Map-Reduce summarization for very large documents.
    1. MAP: Summarize each chunk independently
    2. REDUCE: Combine all mini-summaries into final summary
    """
    api_key = check_anthropic()
    import anthropic

    model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")
    client = anthropic.Anthropic(api_key=api_key)

    print(f"🗺️  MAP phase: Summarizing {len(chunks)} chunks...\n")

    # MAP: Summarize each chunk
    mini_summaries = []
    for chunk in chunks:
        print(f"   Processing chunk {chunk['chunk_id'] + 1}/{len(chunks)}...")
        msg = client.messages.create(
            model=model,
            max_tokens=512,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Summarize this section in 3-4 sentences, preserving "
                        f"all key facts and findings:\n\n{chunk['text']}"
                    ),
                }
            ],
        )
        mini_summaries.append(msg.content[0].text)

    print(f"\n🔄 REDUCE phase: Combining into final {format_name} summary...\n")

    # REDUCE: Combine mini-summaries
    combined = "\n\n---\n\n".join(
        f"Section {i+1}:\n{s}" for i, s in enumerate(mini_summaries)
    )

    instruction = get_format_prompt(format_name)
    final = client.messages.create(
        model=model,
        max_tokens=2048,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Below are summaries of consecutive sections from a long document. "
                    f"Synthesize them into one cohesive summary.\n\n"
                    f"{instruction}\n\n"
                    f"SECTIONS:\n{combined}"
                ),
            }
        ],
    )

    return final.content[0].text


def summarize_text(text: str, format_name: str, model: str = None) -> str:
    """Summarize already-extracted text via Claude API."""
    api_key = check_anthropic()
    import anthropic

    model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")
    client = anthropic.Anthropic(api_key=api_key)

    instruction = get_format_prompt(format_name)

    print(f"🤖 Calling Claude ({model})...\n")

    message = client.messages.create(
        model=model,
        max_tokens=2048,
        messages=[
            {
                "role": "user",
                "content": f"{instruction}\n\nDOCUMENT:\n{text}",
            }
        ],
    )

    return message.content[0].text


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="LLM-powered summarization.")
    parser.add_argument("--file", required=True, help="PDF or text file path")
    parser.add_argument("--format", default="brief",
                        choices=["brief", "detailed", "bullets", "qa"])
    parser.add_argument("--mode", default="native",
                        choices=["native", "text"],
                        help="native = send PDF directly, text = pre-extract")
    args = parser.parse_args()

    try:
        if args.mode == "native" and args.file.lower().endswith(".pdf"):
            result = summarize_with_native_pdf(args.file, args.format)
        else:
            with open(args.file, "r", encoding="utf-8") as f:
                text = f.read()
            result = summarize_text(text, args.format)

        print(result)
    except Exception as e:
        print(f"❌ {e}", file=sys.stderr)
        sys.exit(1)