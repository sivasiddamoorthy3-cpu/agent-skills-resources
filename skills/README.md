# 🛠️ AI Agent Skills Collection

A collection of **three production-ready AI Agent Skills** that follow the open Skills standard. Each skill can be:

- ✅ Run **standalone** from the command line (interactive CLI)
- ✅ Run via **direct script** with CLI arguments (automation-friendly)
- ✅ Invoked by an **AI Agent** (Claude, GPT, Gemini, etc.) using natural language

---

## 📦 Skills Catalog

| # | Skill | Folder | Trigger Example | Purpose |
|---|-------|--------|-----------------|---------|
| 1 | **Daily Standup Formatter** | `daily-standup-formatter/` | *"Format my standup for today"* | Converts updates into Slack/Teams-ready format |
| 2 | **Email Reply Drafter** | `email-reply-drafter/` | *"Draft a professional reply to Sarah"* | Generates polished email replies in Professional or Casual tone |
| 3 | **PDF Summarizer** | `pdf-summerizer/` | *"Summarize this PDF in bullet points"* | Extracts text from PDFs and generates structured summaries (Brief, Detailed, Bullets, Q&A) |

---

## 📁 Project Structure

```text
skills/
├── README.md                          ← This file
├── daily-standup-formatter/
│   ├── SKILL.md                       ← Agent instructions (triggers, workflow, rules)
│   ├── README.md                      ← Human documentation
│   ├── standup_formatter.py           ← Interactive standalone CLI
│   └── scripts/
│       └── format_standup.py          ← Agent-callable script with CLI args
├── email-reply-drafter/
│   ├── SKILL.md                       ← Agent instructions
│   ├── README.md                      ← Human documentation
│   ├── email_drafter.py              ← Interactive standalone CLI
│   ├── scripts/
│   │   └── draft_email.py            ← Agent-callable script with CLI args
│   └── templates/
│       ├── professional.txt           ← Professional tone template
│       └── casual.txt                 ← Casual tone template
└── pdf-summerizer/
    ├── SKILL.md                       ← Agent instructions
    ├── README.md                      ← Human documentation
    ├── pdf_summarizer.py              ← Interactive standalone CLI
    ├── requirements.txt               ← Python dependencies
    ├── .env.example                   ← API key configuration template
    ├── scripts/
    │   ├── summarize_pdf.py           ← Master orchestrator
    │   ├── extract_text.py            ← PDF text extraction + OCR fallback
    │   ├── chunker.py                 ← Token-aware document splitting
    │   ├── llm_summarizer.py          ← Claude API integration
    │   └── ocr_extractor.py           ← Tesseract OCR for scanned PDFs
    ├── templates/
    │   ├── brief.txt                  ← Brief summary template
    │   ├── detailed.txt               ← Detailed summary template
    │   ├── bullet_points.txt          ← Bullet points template
    │   └── qa.txt                     ← Q&A format template
    └── references/
        ├── summarization_guide.md     ← Quality principles
        └── chunking_strategies.md     ← Chunking best practices
```

---

## 🎯 Three Ways to Use These Skills

### **Mode 1: Interactive Standalone CLI**
Run any skill's main Python file directly — perfect for quick testing. No AI agent needed.

```bash
# Standup Formatter
cd skills/daily-standup-formatter
python standup_formatter.py

# Email Drafter
cd skills/email-reply-drafter
python email_drafter.py

# PDF Summarizer (requires: pip install pypdf)
cd skills/pdf-summerizer
pip install -r requirements.txt
python pdf_summarizer.py
```

### **Mode 2: Direct Script with CLI Arguments**
Call scripts directly with arguments — ideal for automation, CI/CD, or piping.

```bash
# Standup Formatter
python skills/daily-standup-formatter/scripts/format_standup.py \
  --yesterday "Completed login API" \
  --today "Building dashboard UI" \
  --blockers "None"

# Email Drafter
python skills/email-reply-drafter/scripts/draft_email.py \
  --recipient "Sarah" \
  --message "I'll send the report by Friday" \
  --tone "Casual" \
  --sender "John"

# PDF Summarizer
python skills/pdf-summerizer/scripts/summarize_pdf.py \
  --file "/path/to/document.pdf" \
  --format brief

# PDF Text Extraction only
python skills/pdf-summerizer/scripts/extract_text.py \
  --file "/path/to/document.pdf" --json
```

### **Mode 3: AI Agent Mode**
Drop the skill folders into your agent's `/skills` directory and invoke them with natural language.

```bash
# Install skills into your agent
cp -r skills/daily-standup-formatter ~/.claude/skills/
cp -r skills/email-reply-drafter ~/.claude/skills/
cp -r skills/pdf-summerizer ~/.claude/skills/
```

Then prompt naturally:
> *"Format my standup. Yesterday I finished the API, today I'm building the dashboard, no blockers."*
> *"Draft a casual email to Sarah saying I'll send the report by Friday."*
> *"Summarize /path/to/report.pdf in bullet points."*

---

## ✅ Prerequisites

| Requirement | Skills | Notes |
|-------------|--------|-------|
| **Python 3.x** | All | Required for all skills |
| **pypdf** | PDF Summarizer | `pip install pypdf` |
| **anthropic** | PDF Summarizer (LLM mode) | `pip install anthropic` — optional, heuristic fallback available |
| **tiktoken** | PDF Summarizer (chunking) | `pip install tiktoken` — optional, word-based fallback available |
| **tesseract + poppler** | PDF Summarizer (OCR) | System packages for scanned PDFs — optional |
| **AI Agent Platform** | All (Mode 3 only) | Claude Code, Windsurf, Cursor, AnythingLLM, etc. |

---

## 🧪 Quick Verification

Run these commands to verify all skills work:

```bash
# 1. Test Standup Formatter
python skills/daily-standup-formatter/scripts/format_standup.py \
  --yesterday "Completed API endpoints" \
  --today "Writing unit tests" \
  --blockers "None"

# 2. Test Email Drafter
python skills/email-reply-drafter/scripts/draft_email.py \
  --recipient "Alex" \
  --message "The project deadline has been moved to next Friday" \
  --tone "Professional" \
  --sender "Jordan"

# 3. Test PDF Summarizer (heuristic mode — no API key needed)
python skills/pdf-summerizer/scripts/summarize_pdf.py \
  --file "/path/to/any.pdf" \
  --format bullets \
  --no-llm
```

---

## 📝 License
Free to use, modify, and distribute.

**Happy Automating! 🎉**