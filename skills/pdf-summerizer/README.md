# 📄 Skill: PDF Summarizer

## 🎯 Description
An advanced AI Agent Skill that extracts text from PDFs and generates structured summaries in multiple formats (brief, detailed, bullet points).

## ✨ Features
- 📑 Extracts text from any text-based PDF
- 🎨 Three summary formats: Brief / Detailed / Bullets
- 🔍 Detects scanned PDFs (recommends OCR)
- 🔒 Handles encrypted PDFs gracefully
- 📊 Reports page count and word count
- 🤖 Two-phase architecture (extract → summarize)

## 📋 Prerequisites
- Python 3.x
- `pypdf` library: `pip install pypdf`

## 🎬 Three Ways to Run

### Mode 1: Standalone Interactive
```bash
python pdf_summarizer.py
```

### Mode 2: As an AI Agent Skill
Drop this folder into your agent's skills directory, then say:
> *"Summarize the report at /path/to/document.pdf in bullet points"*

### Mode 3: Direct Script (Agent-Style)
```bash
# Extract only
python scripts/extract_text.py --file "/path/to/doc.pdf"

# Full summary
python scripts/summarize_pdf.py --file "/path/to/doc.pdf" --format brief
python scripts/summarize_pdf.py --file "/path/to/doc.pdf" --format detailed
python scripts/summarize_pdf.py --file "/path/to/doc.pdf" --format bullets

# JSON output (for piping into other tools)
python scripts/extract_text.py --file "/path/to/doc.pdf" --json
```

## 📁 Files in This Skill

| File | Purpose |
|------|---------|
| `SKILL.md` | AI agent instructions |
| `pdf_summarizer.py` | Interactive standalone version |
| `scripts/extract_text.py` | Phase 1: Text extraction |
| `scripts/summarize_pdf.py` | Phase 2: Summarization |
| `templates/brief.txt` | Brief format template |
| `templates/detailed.txt` | Detailed format template |
| `templates/bullet_points.txt` | Bullet format template |
| `references/summarization_guide.md` | Quality guidance for AI |
| `samples/` | Place test PDFs here |

## 🐛 Troubleshooting

| Issue | Solution |
|-------|----------|
| `ModuleNotFoundError: pypdf` | Run `pip install pypdf` |
| "PDF is encrypted" | Decrypt the PDF first using a tool like `qpdf` |
| "Likely scanned PDF" warning | Use OCR (Tesseract, Adobe Acrobat) before summarizing |
| Empty output | PDF may have unusual encoding — try a different file |
| Path with spaces fails | Wrap path in quotes: `--file "/path/with spaces.pdf"` |

## 🔧 Customization

### Add a new format (e.g., "Q&A")
1. Create `templates/qa.txt`
2. Add entry to `template_map` in `scripts/summarize_pdf.py`
3. Add to `--format` choices in argparse
4. Document it in `SKILL.md`

### Improve summarization quality
The included `heuristic_summary()` is intentionally simple. For better results:
- Use the skill **through an AI agent** (the LLM produces the actual summary)
- Or integrate an LLM API call directly in `summarize_pdf.py`

## 🎯 How It Works (Architecture)

```text
┌─────────────────┐
│  User Request   │  "Summarize report.pdf"
└────────┬────────┘
         ↓
┌─────────────────┐
│  AI Agent       │  Matches → pdf-summarizer skill
└────────┬────────┘
         ↓
┌─────────────────┐
│ extract_text.py │  Phase 1: Pull raw text from PDF
└────────┬────────┘
         ↓
┌─────────────────┐
│summarize_pdf.py │  Phase 2: Apply template + summarize
└────────┬────────┘
         ↓
┌─────────────────┐
│  Final Output   │  Beautiful, structured summary
└─────────────────┘
```