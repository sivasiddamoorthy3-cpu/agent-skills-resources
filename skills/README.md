# 🛠️ AI Agent Skills Collection

A collection of **nine production-ready AI Agent Skills** that follow the open Skills standard. Each skill can be:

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
| 4 | **DCM Capability Updates Summary** | `dcm-capability-updates-summary/` | *"Summarize the DCM repo updates"* | Monitors DCM/dcm-workspace repo, analyzes Markdown changes, sends summary to Teams webhook |
| 5 | **Stale Branch & PR Auditor** | `stale-branch-and-pr-auditor/` | *"Audit stale branches and PRs"* | Audits old/stale pull requests and branches, notifies owners, and keeps the repository clean |
| 6 | **Black Duck Security Scanner (BD Scan)** | `bd-scan/` | *"Run a Black Duck security scan on our codebase"* | Connects with Black Duck to perform vulnerability, license compliance, and policy checks |
| 7 | **Prisma Cloud IaC Scanner** | `prisma-scan/` | *"Scan our Kubernetes/Helm/Terraform manifests for security misconfigurations"* | Analyzes IaC templates (Terraform, CloudFormation, Kubernetes, Helm) against Prisma policies |
| 8 | **Automated Code Reviewer** | `code-review/` | *"Review the changes in this pull request"* | Performs automated peer-reviews of code changes, checking style guides, patterns, and quality |
| 9 | **Review Code Security Report Orchestrator** | `review-code-report/` | *"Generate a security report summary for the recent vulnerability scans"* | Correlates, consolidates, and formats Black Duck, Prisma, and Code Review reports into executive summaries |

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
│       └── draft_email.py            ← Agent-callable script with CLI args
├── pdf-summerizer/
│   ├── SKILL.md                       ← Agent instructions
│   ├── README.md                      ← Human documentation
│   ├── pdf_summarizer.py              ← Interactive standalone CLI
│   ├── requirements.txt               ← Python dependencies
│   ├── .env.example                   ← API key configuration template
│   ├── scripts/
│   │   ├── summarize_pdf.py           ← Master orchestrator
│   │   ├── extract_text.py            ← PDF text extraction + OCR fallback
│   │   ├── chunker.py                 ← Token-aware document splitting
│   │   ├── llm_summarizer.py          ← Claude API integration
│   │   └── ocr_extractor.py           ← Tesseract OCR for scanned PDFs
├── dcm-capability-updates-summary/
│   ├── skill.yaml                     ← Skill metadata
│   ├── SKILL.md                       ← Agent instructions
│   ├── README.md                      ← Human documentation
│   ├── requirements.txt               ← Python dependencies
│   ├── config/
│   │   └── .env.example               ← Configuration template
│   └── scripts/
│       └── run.py                     ← Core tracking and notifier orchestrator script
├── stale-branch-and-pr-auditor/
│   ├── skill.yaml                     ← Skill metadata
│   ├── SKILL.md                       ← Agent instructions
│   ├── README.md                      ← Human documentation
│   └── scripts/
│       └── run.py                     ← Auditor implementation script
├── bd-scan/
│   ├── skill.yaml                     ← Skill metadata
│   ├── SKILL.md                       ← Agent instructions
│   ├── README.md                      ← Human documentation
│   └── scripts/
│       └── run.py                     ← Black Duck scan runner/integrator script
├── prisma-scan/
│   ├── skill.yaml                     ← Skill metadata
│   ├── SKILL.md                       ← Agent instructions
│   ├── README.md                      ← Human documentation
│   └── scripts/
│       └── run.py                     ← Prisma scanner implementation script
├── code-review/
│   ├── skill.yaml                     ← Skill metadata
│   ├── SKILL.md                       ← Agent instructions
│   ├── README.md                      ← Human documentation
│   ├── review-checklist.md            ← Standard review rules
│   └── severity-guide.md              ← Review finding severity classifications
└── review-code-report/
    ├── skill.yaml                     ← Skill metadata
    ├── SKILL.md                       ← Agent instructions
    ├── README.md                      ← Human documentation
    └── scripts/
        ├── run.py                     ← Report Orchestrator runner
        ├── align_with_standards.py    ← Align findings with compliance standards
        ├── check_status.py            ← Check status of running reports
        ├── consolidate_results.py     ← Consolidate Prisma/Black Duck/Code Review findings
        ├── generate_report.py         ← Render report documents
        ├── trigger_pipelines.py       ← Trigger external scan pipelines
        └── upload_results.py          ← Push findings to central repositories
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

# DCM Capability Updates Summary
python skills/dcm-capability-updates-summary/scripts/run.py \
  --env-file skills/dcm-capability-updates-summary/config/.env \
  --dry-run

# Stale Branch & PR Auditor
python skills/stale-branch-and-pr-auditor/scripts/run.py \
  --days 30 \
  --dry-run

# Black Duck Scan
python skills/bd-scan/scripts/run.py \
  --repo-dir "/path/to/repo" \
  --output-file "bd-report.json" \
  --dry-run

# Prisma Cloud IaC Scan
python skills/prisma-scan/scripts/run.py \
  --iac-path "/path/to/iac-templates" \
  --report-format "summary"

# Automated Code Review
# Review the current HEAD commit vs main
python skills/code-review/scripts/run.py \
  --diff-target "main"

# Consolidated Security Report Generation
python skills/review-code-report/scripts/run.py \
  --project "DCM-Workspace" \
  --consolidate \
  --standards-align "OWASP,NIST"
```

### **Mode 3: AI Agent Mode**
Drop the skill folders into your agent's `/skills` directory and invoke them with natural language.

```bash
# Install skills into your agent
cp -r skills/daily-standup-formatter ~/.claude/skills/
cp -r skills/email-reply-drafter ~/.claude/skills/
cp -r skills/pdf-summerizer ~/.claude/skills/
cp -r skills/dcm-capability-updates-summary ~/.claude/skills/
cp -r skills/stale-branch-and-pr-auditor ~/.claude/skills/
cp -r skills/bd-scan ~/.claude/skills/
cp -r skills/prisma-scan ~/.claude/skills/
cp -r skills/code-review ~/.claude/skills/
cp -r skills/review-code-report ~/.claude/skills/
```

Then prompt naturally:
> *"Format my standup. Yesterday I finished the API, today I'm building the dashboard, no blockers."*
> *"Draft a casual email to Sarah saying I'll send the report by Friday."*
> *"Summarize /path/to/report.pdf in bullet points."*
> *"Summarize DCM workspace capability changes from the last 5 days."*
> *"Audit stale pull requests and branches older than 30 days."*
> *"Trigger a Black Duck scan on our repository under /path/to/project."*
> *"Run a Prisma Cloud scan on our Terraform files in the Terraform directory."*
> *"Review my PR branch and perform standard code style alignment checks."*
> *"Consolidate the latest Black Duck and Prisma scan reports and generate an OWASP compliance summary."*

---

## ✅ Prerequisites

| Requirement | Skills | Notes |
|-------------|--------|-------|
| **Python 3.x** | All | Required for all skills |
| **pypdf** | PDF Summarizer | `pip install pypdf` |
| **anthropic** | PDF Summarizer (LLM mode) | `pip install anthropic` — optional, heuristic fallback available |
| **tiktoken** | PDF Summarizer (chunking) | `pip install tiktoken` — optional, word-based fallback available |
| **tesseract + poppler** | PDF Summarizer (OCR) | System packages for scanned PDFs — optional |
| **requests** | DCM Capability, Stale Branch, BD Scan, Prisma, Review Report | `pip install requests` |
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