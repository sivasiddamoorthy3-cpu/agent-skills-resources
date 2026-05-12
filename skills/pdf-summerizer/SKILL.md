---
name: pdf-summarizer
description: Use this skill when the user wants to summarize, analyze, or extract key information from a PDF document — including scanned PDFs (uses OCR) and very large PDFs (uses chunking). Triggers on phrases like "summarize this PDF", "what does this document say", "extract key points from", "give me highlights", "analyze [filename].pdf", or when a PDF path is provided. Supports brief, detailed, bullet-point, and Q&A formats. Powered by Claude API for high-quality results.
version: 2.0.0
author: Your Name
---

# PDF Summarizer (v2.0 Enhanced)

## 🎯 Purpose
Production-grade PDF summarization with intelligent pipeline routing:
- **Small PDFs** → Direct Claude API with native PDF support
- **Large PDFs** → Smart chunking + Map-Reduce
- **Scanned PDFs** → Automatic OCR fallback
- **No API key** → Local heuristic summarization

## ✨ Capabilities
- 🔍 OCR for scanned PDFs (Tesseract)
- 🤖 Claude API integration with native PDF support
- ✂️ Token-aware smart chunking (800 tokens, 100 overlap)
- 💾 Automatic caching to avoid re-processing
- 📊 Map-Reduce for documents >50K tokens
- 🎨 4 output formats: brief, detailed, bullets, Q&A

## 📋 Prerequisites
- Python 3.x
- `pip install -r requirements.txt`
- ANTHROPIC_API_KEY in `.env` file (for LLM features)
- Tesseract + Poppler (for OCR features)

## 🔄 Workflow Steps

### Step 1: Validate Input
- Confirm PDF path provided and file exists
- If missing: *"Which PDF would you like me to summarize?"*

### Step 2: Auto-Select Strategy
- File size < 32MB AND pages < 100 → **native** mode (best quality)
- Larger files → **chunked** mode (map-reduce)
- Scanned PDF detected → automatic **OCR** preprocessing
- No API key → **heuristic** fallback

### Step 3: Detect Format
- Default: **brief**
- "detailed", "thorough" → **detailed**
- "bullets", "key points" → **bullets**
- "Q&A", "questions" → **qa**

### Step 4: Execute
- Run: `scripts/summarize_pdf.py --file "<path>" --format "<format>"`
- Cache result for future requests

### Step 5: Return Output
- Display formatted summary
- Note strategy used (cached/native/chunked/OCR)
- Offer follow-ups

## ✅ Rules & Constraints

**MUST DO:**
- Always validate file existence first
- Use cache when available (saves API costs)
- Warn user if OCR is needed but unavailable
- Preserve factual accuracy

**MUST NOT DO:**
- Do not invent content not in the document
- Do not bypass cache without good reason
- Do not run OCR if regular extraction succeeded
- Do not expose API keys in output

## 💡 Example Usage

**User:** *"Summarize /Users/me/research_paper.pdf in bullet points"*

**Agent:**
1. Validate file → ✅
2. Detect strategy → native (small PDF + API available)
3. Run: `scripts/summarize_pdf.py --file "..." --format bullets`
4. Return formatted output with cache notification

## 📚 References
- `references/summarization_guide.md` — Quality principles
- `references/chunking_strategies.md` — Chunking deep-dive

## 📝 Changelog
- **v2.0.0** — Added OCR, LLM, chunking, caching, Q&A format
- **v1.0.0** — Initial release