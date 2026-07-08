# 🛠️ Agent Skills Resources

A comprehensive collection of **production-ready AI Agent Skills** with guides, templates, and best practices for building and using the open Skills standard.

> **What are Skills?** Self-contained folders with a `SKILL.md` file that teach AI agents (Claude, GPT, Gemini, etc.) how to perform specific, repeatable tasks — like giving your AI a specialized playbook.

---

## 📦 Available Skills

| # | Skill | Description | Complexity | Dependencies |
|---|-------|-------------|------------|--------------|
| 1 | [**Daily Standup Formatter**](skills/daily-standup-formatter/) | Formats daily updates into Slack/Teams-ready messages | Simple | Python 3.x only |
| 2 | [**Email Reply Drafter**](skills/email-reply-drafter/) | Drafts professional or casual email replies using templates | Simple | Python 3.x only |
| 3 | [**PDF Summarizer**](skills/pdf-summerizer/) | Extracts and summarizes PDFs with OCR, chunking, and LLM support | Advanced | Python 3.x + pypdf (+ optional: anthropic, tiktoken, tesseract) |
| 4 | [**DCM Capability Updates Summary**](skills/dcm-capability-updates-summary/) | Monitors DCM/dcm-workspace repo, analyzes Markdown changes, sends summary to Teams webhook | Medium | Python 3.x + requests |
| 5 | [**Stale Branch & PR Auditor**](skills/stale-branch-and-pr-auditor/) | Audits old/stale pull requests and branches, notifies owners, and keeps the repository clean | Medium | Python 3.x + requests |
| 6 | [**Black Duck Security Scanner (BD Scan)**](skills/bd-scan/) | Connects with Black Duck to perform vulnerability, license compliance, and policy checks | Advanced | Python 3.x + requests |
| 7 | [**Prisma Cloud IaC Scanner**](skills/prisma-scan/) | Analyzes IaC templates (Terraform, CloudFormation, Kubernetes, Helm) against Prisma policies | Advanced | Python 3.x + requests |
| 8 | [**Automated Code Reviewer**](skills/code-review/) | Performs automated peer-reviews of code changes, checking style guides, patterns, and quality | Advanced | Python 3.x |
| 9 | [**Review Code Security Report Orchestrator**](skills/review-code-report/) | Correlates, consolidates, and formats Black Duck, Prisma, and Code Review reports into executive summaries | Advanced | Python 3.x + requests |

---

## 🤖 Available Agents

This repository hosts pre-configured, production-ready AI agents designed to automate complex, multi-step engineering tasks:

### 🛡️ [**Security Report Agent**](agents/security-report-agent/)
An autonomous agent specialized in orchestrating security tooling, evaluating reports, aligning findings with industry compliance standards (e.g., OWASP, NIST), and summarizing them for stakeholders.
- **Location**: `agents/security-report-agent/`
- **Usecase**: Ideal for automatic security analysis in CI/CD pipeline runs, overnight audit schedulers, or automated PR reviews.
- **Skills Integrated**: Invokes `bd-scan`, `prisma-scan`, `code-review`, and `review-code-report` to generate consolidated quality gates.

---

## 🏆 Hackathon Projects

We host complete end-to-end hackathon implementations showcasing agentic capabilities applied to real-world infrastructure and platform challenges:

### 🚀 [**Dell E-Launchpad AI Agent Onboarding**](hackathon/dell-e-launcpad-ai-agent-onboarding/)
A highly integrated, production-grade onboarding agent built to streamline and automate new developer setups, tool configurations, verification routines, and enterprise integrations.
- **Location**: `hackathon/dell-e-launcpad-ai-agent-onboarding/`
- **Usecase**: Accelerates developer onboarding by configuring secure dev workspaces, testing platform connectivity (Okta, Nexus integrations), downloading key platform dependencies, and executing validation tests autonomously.

### 📟 [**Agentic AI Hackathon 2026 - Serviceability**](hackathon/agentic-ai-hackathon-26-serviceability/)
A comprehensive serviceability agent designed to parse hardware warnings/alerts, check runtime system metrics, query diagnostic playbooks, and formulate clear corrective resolution paths autonomously.
- **Location**: `hackathon/agentic-ai-hackathon-26-serviceability/`
- **Usecase**: Automated datacenter alerts troubleshooting, alert classification, and resolution routing.

### 🌐 [**ISG Hackathon 2026 - Dell Connectivity Manager**](hackathon/isg-hackathon-2026-dell-connectivity-manager/)
An end-to-end integration demonstrating advanced generative workflows applied to Dell Connectivity Manager, compiling full specs, generating frontends/backends, and storing confluence documentation.
- **Location**: `hackathon/isg-hackathon-2026-dell-connectivity-manager/`
- **Usecase**: Blueprint for generating mock microservices, building front-end portals, and preparing technical specifications automatically.

---

## 🔄 Automated Workflows

We provide multi-step operational playbooks (Workflows) that guide agents or developers through complex integration sequences:

### 📋 [**Security Code Report Workflow**](workflows/security-code-report/)
A systematic workflow outlining how to coordinate third-party scans, process outputs, and generate standard-aligned executive briefs.
- **Location**: `workflows/security-code-report/`
- **Usecase**: Steps for pulling changes from target repositories, spinning up temporary containers/environments, executing Black Duck & Prisma, consolidating files, and uploading findings.

---

---

## 🏗️ Repository Structure

```text
agent-skills-resources/
├── README.md                          ← This file — project overview
├── SKILL-template.md                  ← Template for creating new skills
├── agent-skills-guide.md              ← Complete guide to Agent Skills
├── agent-skills-cheatsheet.md         ← Quick reference cheat sheet
│
├── agents/                            ← Autonomous Agent definitions
│   └── security-report-agent/         ← Security Report Agent folder
│
├── hackathon/                         ← Advanced AI Hackathon implementations
│   ├── agentic-ai-hackathon-26-serviceability/ ← Datacenter Serviceability Agent
│   ├── isg-hackathon-2026-dell-connectivity-manager/ ← Dell Connectivity Manager Blueprint
│   └── dell-e-launcpad-ai-agent-onboarding/ ← Enterprise Developer Onboarding Agent
│
├── workflows/                         ← Multi-step playbooks/workflows
│   └── security-code-report/          ← Consolidated scanning pipeline playbook
│
└── skills/                            ← All skills live here
    ├── README.md                      ← Skills catalog with execution guides
```,old_string:
    │
    ├── daily-standup-formatter/       ── Skill 1
    │   ├── SKILL.md                   ← Agent instructions
    │   ├── README.md                  ← Human documentation
    │   ├── standup_formatter.py       ← Interactive standalone CLI
    │   └── scripts/
    │       └── format_standup.py      ← Agent-callable script (CLI args)
    │
    ├── email-reply-drafter/           ── Skill 2
    │   ├── SKILL.md                   ← Agent instructions
    │   ├── README.md                  ← Human documentation
    │   ├── email_drafter.py           ← Interactive standalone CLI
    │   ├── scripts/
    │   │   └── draft_email.py         ← Agent-callable script (CLI args)
    │   └── templates/
    │       ├── professional.txt       ← Professional tone template
    │       └── casual.txt             ← Casual tone template
    │
    ├── pdf-summerizer/                ── Skill 3
    │   ├── SKILL.md                   ← Agent instructions
    │   ├── README.md                  ← Human documentation
    │   ├── pdf_summarizer.py          ← Interactive standalone CLI
    │   ├── requirements.txt           ← Python dependencies
    │   ├── .env.example               ← API key config template
    │   ├── scripts/
    │   │   ├── summarize_pdf.py       ← Master orchestrator
    │   │   ├── extract_text.py        ← Text extraction + OCR fallback
    │   │   ├── chunker.py            ← Token-aware chunking
    │   │   ├── llm_summarizer.py      ← Claude API integration
    │   │   └── ocr_extractor.py       ← Tesseract OCR
    │   ├── templates/                 ← Output format templates
    │   │   ├── brief.txt
    │   │   ├── detailed.txt
    │   │   ├── bullet_points.txt
    │   │   └── qa.txt
    │   └── references/                ← Knowledge base
    │       ├── summarization_guide.md
    │       └── chunking_strategies.md
    │
    ├── dcm-capability-updates-summary/ ── Skill 4
    │   ├── skill.yaml                 ← Skill metadata
    │   ├── SKILL.md                   ← Agent instructions
    │   ├── README.md                  ← Human documentation
    │   ├── requirements.txt           ← Python dependencies
    │   ├── config/
    │   │   └── .env.example           ← Configuration template
    │   └── scripts/
    │       └── run.py                 ← Core tracking and notifier orchestrator script
    │
    ├── stale-branch-and-pr-auditor/   ── Skill 5
    │   ├── skill.yaml                 ← Skill metadata
    │   ├── SKILL.md                   ← Agent instructions
    │   ├── README.md                  ← Human documentation
    │   └── scripts/
    │       └── run.py                 ← Auditor implementation script
    │
    ├── bd-scan/                       ── Skill 6
    │   ├── skill.yaml                 ← Skill metadata
    │   ├── SKILL.md                   ← Agent instructions
    │   ├── README.md                  ← Human documentation
    │   └── scripts/
    │       └── run.py                 ← Scan runner script
    │
    ├── prisma-scan/                   ── Skill 7
    │   ├── skill.yaml                 ← Skill metadata
    │   ├── SKILL.md                   ← Agent instructions
    │   ├── README.md                  ← Human documentation
    │   └── scripts/
    │       └── run.py                 ← Scan runner script
    │
    ├── code-review/                   ── Skill 8
    │   ├── skill.yaml                 ← Skill metadata
    │   ├── SKILL.md                   ← Agent instructions
    │   ├── README.md                  ← Human documentation
    │   ├── review-checklist.md        ← Checklist details
    │   └── severity-guide.md          ← Severity guide details
    │
    └── review-code-report/            ── Skill 9
        ├── skill.yaml                 ← Skill metadata
        ├── SKILL.md                   ← Agent instructions
        ├── README.md                  ← Human documentation
        └── scripts/
            ├── run.py                 ← Orchestrator script
            ├── align_with_standards.py
            ├── check_status.py
            ├── consolidate_results.py
            ├── generate_report.py
            ├── trigger_pipelines.py
            └── upload_results.py
```

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.x** (required for all skills)
- **pip** (for installing PDF Summarizer dependencies)
- No AI agent required for standalone/script modes

### Clone & Navigate

```bash
git clone <repository-url>
cd agent-skills-resources
```

---

## ▶️ Execution Guide — Step by Step

Each skill supports **three execution modes**. Pick the one that fits your workflow.

### Skill 1: Daily Standup Formatter

**What it does**: Takes yesterday's work, today's plan, and blockers → outputs a formatted Slack/Teams message.

#### Mode A — Interactive CLI
```bash
cd skills/daily-standup-formatter
python standup_formatter.py
```
You'll be prompted for:
1. What you did yesterday
2. What you're working on today
3. Any blockers

#### Mode B — Direct Script (CLI Arguments)
```bash
python skills/daily-standup-formatter/scripts/format_standup.py \
  --yesterday "Completed login API and code review" \
  --today "Building dashboard UI components" \
  --blockers "Waiting on design assets from UX team"
```

#### Mode C — AI Agent
> *"Format my standup. Yesterday I finished the login API, today I'm building the dashboard, blocked on design assets."*

#### Expected Output
```text
Good morning team! ☀️

**Yesterday:**
- Completed login API and code review

**Today:**
- Building dashboard UI components

**Blockers:**
- Waiting on design assets from UX team
```

---

### Skill 2: Email Reply Drafter

**What it does**: Takes a recipient, message, tone, and sender → outputs a formatted email reply.

#### Mode A — Interactive CLI
```bash
cd skills/email-reply-drafter
python email_drafter.py
```
You'll be prompted for:
1. Recipient's name
2. Key message / main points
3. Tone (Professional or Casual)
4. Your name

#### Mode B — Direct Script (CLI Arguments)
```bash
# Professional tone
python skills/email-reply-drafter/scripts/draft_email.py \
  --recipient "Sarah" \
  --message "The quarterly report has been reviewed and approved" \
  --tone "Professional" \
  --sender "Jordan"

# Casual tone
python skills/email-reply-drafter/scripts/draft_email.py \
  --recipient "Mike" \
  --message "I'll send the files over by end of day" \
  --tone "Casual" \
  --sender "Alex"
```

#### Mode C — AI Agent
> *"Draft a professional reply to Sarah saying the quarterly report has been reviewed and approved. Sign as Jordan."*

#### Expected Output (Professional)
```text
Dear Sarah,

Thank you for reaching out.

The quarterly report has been reviewed and approved.

Please let me know if you need any further information.

Sincerely,
Jordan
```

#### Expected Output (Casual)
```text
Hi Mike,

Thank you for reaching out.

I'll send the files over by end of day.

Please let me know if you need any further information.

Best,
Alex
```

#### Customizing Templates
Edit files in `skills/email-reply-drafter/templates/` using these placeholders:
- `{{RECIPIENT}}` — Recipient's name
- `{{MESSAGE}}` — Key message content
- `{{SENDER}}` — Sender's name

---

### Skill 3: PDF Summarizer

**What it does**: Extracts text from PDFs and generates structured summaries. Supports multiple strategies (native Claude API, chunked map-reduce, OCR, heuristic fallback).

#### Step 1 — Install Dependencies
```bash
cd skills/pdf-summerizer

# Minimum (text extraction + heuristic summary)
pip install pypdf

# Full features (LLM + chunking + OCR)
pip install -r requirements.txt
```

#### Step 2 — Configure API Key (Optional — for LLM mode)
```bash
cp .env.example .env
# Edit .env and add your Anthropic API key:
# ANTHROPIC_API_KEY=sk-ant-your-key-here
```

#### Mode A — Interactive CLI
```bash
python pdf_summarizer.py
```
You'll be prompted for:
1. Path to your PDF file
2. Summary format (Brief / Detailed / Bullet Points)

#### Mode B — Direct Script (CLI Arguments)
```bash
# Brief summary (heuristic — no API key needed)
python scripts/summarize_pdf.py \
  --file "/path/to/document.pdf" \
  --format brief \
  --no-llm

# Detailed summary with LLM (requires API key)
python scripts/summarize_pdf.py \
  --file "/path/to/document.pdf" \
  --format detailed

# Bullet points
python scripts/summarize_pdf.py \
  --file "/path/to/document.pdf" \
  --format bullets

# Q&A format
python scripts/summarize_pdf.py \
  --file "/path/to/document.pdf" \
  --format qa

# Force a specific strategy
python scripts/summarize_pdf.py \
  --file "/path/to/document.pdf" \
  --format brief \
  --strategy heuristic

# JSON output (for piping into other tools)
python scripts/summarize_pdf.py \
  --file "/path/to/document.pdf" \
  --format brief \
  --json

# Extract text only (no summary)
python scripts/extract_text.py \
  --file "/path/to/document.pdf"

# Extract text as JSON
python scripts/extract_text.py \
  --file "/path/to/document.pdf" \
  --json
```

#### Mode C — AI Agent
> *"Summarize /path/to/report.pdf in bullet points."*

#### PDF Summarizer Strategy Selection
The summarizer automatically picks the best strategy:

| Condition | Strategy | Description |
|-----------|----------|-------------|
| PDF < 32MB and < 100 pages + API key | **Native** | Sends PDF directly to Claude (best quality) |
| PDF > 32MB or > 100 pages + API key | **Chunked** | Extracts → chunks → map-reduce via Claude |
| Scanned PDF detected | **OCR** | Tesseract OCR preprocessing → then summarize |
| No API key | **Heuristic** | Local sentence-extraction fallback (no cost) |

#### Summary Formats

| Format | Output Style | Best For |
|--------|-------------|----------|
| `brief` | 3-5 sentences | Quick overviews, executive summaries |
| `detailed` | Structured sections (Overview + Topics + Conclusions) | Reports, research papers |
| `bullets` | 5-10 bullet points | Key takeaways, presentations |
| `qa` | 5-8 question-answer pairs | Study material, interview prep |

---

## 📚 Documentation & Guides

| Document | Purpose | Audience |
|----------|---------|----------|
| [**agent-skills-guide.md**](agent-skills-guide.md) | Complete guide to understanding and building Skills | Developers new to Skills |
| [**agent-skills-cheatsheet.md**](agent-skills-cheatsheet.md) | Quick reference card | Developers who know Skills |
| [**SKILL-template.md**](SKILL-template.md) | Copy-paste template for creating new skills | Skill authors |
| [**skills/README.md**](skills/README.md) | Skills catalog with execution examples | All users |

---

## 🔨 Creating a New Skill

### Step 1: Create the folder structure
```bash
mkdir -p skills/my-new-skill/{scripts,templates,references}
```

### Step 2: Create `SKILL.md` with YAML frontmatter
```yaml
---
name: my-new-skill
description: Use this skill when the user wants to [SPECIFIC ACTION]. Triggers on phrases like "...", "...", or "...".
version: 1.0.0
author: Your Name
---

# My New Skill

## 🎯 Purpose
What this skill does and why it exists.

## 🔄 Workflow Steps
### Step 1: Gather Input
- Collect required information from user
### Step 2: Execute
- Run: `scripts/my_script.py`
### Step 3: Return Output
- Display formatted result

## ✅ Rules & Constraints
**MUST DO:** ...
**MUST NOT DO:** ...
```

### Step 3: Add scripts, templates, and references as needed

### Step 4: Test it
```bash
# Test the script directly
python skills/my-new-skill/scripts/my_script.py --arg "value"

# Test via AI agent
# > "Trigger phrase that matches your SKILL.md description"
```

> See [**SKILL-template.md**](SKILL-template.md) for a complete template with all sections.

---

## 🔄 How Skills Work (Architecture)

```mermaid
flowchart TD
    A["User Request"] --> B{"Agent scans /skills"}
    B -->|"Stage 1: Discovery"| C["Load SKILL.md metadata only\n(name + description)"]
    C --> D{"Does request match\na skill description?"}
    D -->|No| E["Handle normally\n(general LLM response)"]
    D -->|Yes| F["Stage 2: Activation\nLoad full SKILL.md"]
    F --> G["Stage 3: Execution\nFollow workflow steps"]
    G --> H{"Skill has scripts?"}
    H -->|Yes| I["Run scripts/\nwith CLI arguments"]
    H -->|No| J["Agent follows\nmarkdown instructions"]
    I --> K["Return formatted output"]
    J --> K

    style A fill:#3b82f6,color:#fff
    style F fill:#8b5cf6,color:#fff
    style G fill:#10b981,color:#fff
    style K fill:#f59e0b,color:#fff
```

### The 3-Stage Lifecycle

| Stage | What Happens | Token Cost |
|-------|-------------|------------|
| **1. Discovery** | Agent scans `/skills` folder, reads only YAML metadata (name + description) | Very Low |
| **2. Activation** | User prompt semantically matches a skill description → full `SKILL.md` is loaded | Medium |
| **3. Execution** | Agent follows step-by-step instructions, runs scripts, applies templates | Output Only |

---

## 🧪 Verification — Test All Skills

Run these commands from the repository root to verify everything works:

```bash
# ──────────────────────────────────────────────
# Test 1: Daily Standup Formatter
# ──────────────────────────────────────────────
echo "=== Testing Standup Formatter ==="
python skills/daily-standup-formatter/scripts/format_standup.py \
  --yesterday "Completed API endpoints and wrote unit tests" \
  --today "Building the dashboard UI and integrating charts" \
  --blockers "Waiting on design mockups from the UX team"

echo ""

# ──────────────────────────────────────────────
# Test 2: Email Reply Drafter (Professional)
# ──────────────────────────────────────────────
echo "=== Testing Email Drafter (Professional) ==="
python skills/email-reply-drafter/scripts/draft_email.py \
  --recipient "Sarah Chen" \
  --message "The quarterly report has been reviewed and approved. All deliverables are on track" \
  --tone "Professional" \
  --sender "Jordan Kim"

echo ""

# ──────────────────────────────────────────────
# Test 3: Email Reply Drafter (Casual)
# ──────────────────────────────────────────────
echo "=== Testing Email Drafter (Casual) ==="
python skills/email-reply-drafter/scripts/draft_email.py \
  --recipient "Mike" \
  --message "I'll send the project files over by end of day tomorrow" \
  --tone "Casual" \
  --sender "Alex"

echo ""

# ──────────────────────────────────────────────
# Test 4: PDF Summarizer (requires: pip install pypdf)
# ──────────────────────────────────────────────
echo "=== Testing PDF Text Extraction ==="
# Replace with path to any PDF on your system
# python skills/pdf-summerizer/scripts/extract_text.py \
#   --file "/path/to/document.pdf" --json
```

---

## 🐛 Troubleshooting

| Issue | Skill | Solution |
|-------|-------|---------|
| `ModuleNotFoundError: No module named 'draft_email'` | Email Drafter | Run from the skill's root directory: `cd skills/email-reply-drafter` |
| `ModuleNotFoundError: No module named 'format_standup'` | Standup Formatter | Run from the skill's root directory: `cd skills/daily-standup-formatter` |
| `ModuleNotFoundError: No module named 'pypdf'` | PDF Summarizer | Install: `pip install pypdf` |
| `Template not found` | Email Drafter | Ensure `templates/` folder exists with `professional.txt` and `casual.txt` |
| `PDF is encrypted` | PDF Summarizer | Decrypt the PDF first using `qpdf` or Adobe Acrobat |
| `No API key found` | PDF Summarizer | Copy `.env.example` to `.env` and add your Anthropic API key, or use `--no-llm` flag |
| Path with spaces fails | All | Wrap paths in quotes: `--file "/path/with spaces/doc.pdf"` |

---

## 📝 License

Free to use, modify, and distribute.

---

**Happy Automating! 🎉**
