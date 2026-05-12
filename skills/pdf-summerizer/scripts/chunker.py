"""
Smart Chunker - Token-Aware Document Splitting
-----------------------------------------------
Implements current best practices:
- Token alignment with embedding models (CL100K_BASE)
- Target chunk size: 512-1024 tokens
- Markdown header-based splitting when possible
- Sentence boundary preservation
"""

import re
import sys


def get_tokenizer():
    """Lazy load tiktoken for token counting."""
    try:
        import tiktoken
        return tiktoken.get_encoding("cl100k_base")
    except ImportError:
        print("⚠️  tiktoken not installed. Using approximate word-based chunking.", file=sys.stderr)
        return None


def count_tokens(text: str, tokenizer=None) -> int:
    """Count tokens (or approximate by words * 1.3 if tiktoken unavailable)."""
    if tokenizer:
        return len(tokenizer.encode(text))
    return int(len(text.split()) * 1.3)


def split_by_markdown_headers(text: str) -> list:
    """Split text by markdown headers if present."""
    # Match # / ## / ### headers
    pattern = r"(?=^#{1,3}\s)"
    sections = re.split(pattern, text, flags=re.MULTILINE)
    return [s.strip() for s in sections if s.strip()]


def split_by_sentences(text: str) -> list:
    """Naive but effective sentence splitter."""
    text = re.sub(r"\s+", " ", text)
    sentences = re.split(r"(?<=[.!?])\s+", text)
    return [s.strip() for s in sentences if s.strip()]


def chunk_text(
    text: str,
    target_tokens: int = 800,
    overlap_tokens: int = 100,
    use_markdown: bool = True,
) -> list:
    """
    Smart chunk a long document.

    Strategy:
    1. Try markdown-header chunking first (preserves structure)
    2. Fall back to sentence-aware chunking with overlap
    3. Maintains 800-token target with 100-token overlap

    Args:
        text: Full document text
        target_tokens: Ideal chunk size (current best practice: 512-1024)
        overlap_tokens: Tokens to repeat between chunks for context continuity
        use_markdown: Try header-based chunking first

    Returns:
        List of chunk dictionaries
    """
    tokenizer = get_tokenizer()
    chunks = []

    # Strategy 1: Markdown header-based chunking
    if use_markdown and re.search(r"^#{1,3}\s", text, re.MULTILINE):
        sections = split_by_markdown_headers(text)
        for i, section in enumerate(sections):
            section_tokens = count_tokens(section, tokenizer)
            if section_tokens <= target_tokens * 1.5:
                chunks.append({
                    "chunk_id": i,
                    "method": "markdown_header",
                    "tokens": section_tokens,
                    "text": section,
                })
            else:
                # Section too big — sub-chunk it
                sub_chunks = _sentence_chunk(section, target_tokens, overlap_tokens, tokenizer)
                for sc in sub_chunks:
                    sc["chunk_id"] = len(chunks)
                    sc["method"] = "markdown_header_split"
                    chunks.append(sc)
        return chunks

    # Strategy 2: Sentence-aware chunking
    return _sentence_chunk(text, target_tokens, overlap_tokens, tokenizer)


def _sentence_chunk(text: str, target_tokens: int, overlap_tokens: int, tokenizer) -> list:
    """Sentence-aware chunking with overlap."""
    sentences = split_by_sentences(text)
    chunks = []
    current_chunk = []
    current_tokens = 0
    chunk_id = 0

    for sentence in sentences:
        sentence_tokens = count_tokens(sentence, tokenizer)

        if current_tokens + sentence_tokens > target_tokens and current_chunk:
            # Save current chunk
            chunk_text_str = " ".join(current_chunk)
            chunks.append({
                "chunk_id": chunk_id,
                "method": "sentence_aware",
                "tokens": current_tokens,
                "text": chunk_text_str,
            })
            chunk_id += 1

            # Build overlap from tail of previous chunk
            overlap_chunk = []
            overlap_count = 0
            for s in reversed(current_chunk):
                t = count_tokens(s, tokenizer)
                if overlap_count + t <= overlap_tokens:
                    overlap_chunk.insert(0, s)
                    overlap_count += t
                else:
                    break
            current_chunk = overlap_chunk + [sentence]
            current_tokens = overlap_count + sentence_tokens
        else:
            current_chunk.append(sentence)
            current_tokens += sentence_tokens

    # Add final chunk
    if current_chunk:
        chunks.append({
            "chunk_id": chunk_id,
            "method": "sentence_aware",
            "tokens": current_tokens,
            "text": " ".join(current_chunk),
        })

    return chunks


def main():
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Chunk a text document.")
    parser.add_argument("--file", required=True, help="Path to text file")
    parser.add_argument("--target", type=int, default=800)
    parser.add_argument("--overlap", type=int, default=100)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    with open(args.file, "r", encoding="utf-8") as f:
        text = f.read()

    chunks = chunk_text(text, args.target, args.overlap)

    if args.json:
        print(json.dumps(chunks, indent=2))
    else:
        print(f"📊 Created {len(chunks)} chunks\n")
        for c in chunks:
            print(f"--- Chunk {c['chunk_id']} ({c['tokens']} tokens, {c['method']}) ---")
            print(c['text'][:200] + "...\n")


if __name__ == "__main__":
    main()