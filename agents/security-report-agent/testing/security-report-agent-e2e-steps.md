# Security Review — End-to-End Demo and Test Guide

This document is a **complete walkthrough** for anyone who wants to understand,
demo, or test the security review tooling in the agent-toolkit. It covers every
layer — Skill, Workflow, and Agent — explains *why* each exists, and provides
copy-pastable commands so you can run everything yourself from scratch.

> **Audience:** New team members, demo presenters, QA engineers, and anyone
> evaluating the security review capabilities.

---

## Table of Contents

1. [Why Do We Need This?](#1-why-do-we-need-this)
2. [Concepts: Skill vs Workflow vs Agent](#2-concepts-skill-vs-workflow-vs-agent)
3. [Architecture Overview](#3-architecture-overview)
4. [How the Agent Works Autonomously — Step by Step](#4-how-the-agent-works-autonomously--step-by-step)
5. [Prerequisites (One-Time Setup)](#5-prerequisites-one-time-setup)
6. [Part A: Run the Skill (review-code-report)](#6-part-a-run-the-skill)
7. [Part B: Run the Workflows](#7-part-b-run-the-workflows)
8. [Part C: Run the Agent (security-report-agent)](#8-part-c-run-the-agent)
9. [Part D: Run Everything Combined](#9-part-d-run-everything-combined)
10. [Understanding the Output](#10-understanding-the-output)
11. [Presenting the Demo](#11-presenting-the-demo)
12. [Troubleshooting](#12-troubleshooting)
13. [FAQ](#13-faq)

---

## 1. Why Do We Need This?

### The Problem

Every pull request and every repository can introduce security vulnerabilities:

- **Dependency CVEs** — A Go module, Python package, or npm dependency you
  pulled in has a known vulnerability (e.g., CVE-2024-45337 in
  `golang.org/x/crypto`). You won't know unless you scan.
- **IaC Misconfigurations** — A Dockerfile runs as root, a Kubernetes manifest
  exposes a port publicly, or a Terraform resource has no encryption at rest.
- **Hardcoded Secrets** — An API key, database password, or token accidentally
  committed to source control.

Manual security reviews are slow, inconsistent, and easy to skip under deadline
pressure. Teams need **automated, continuous scanning** that catches issues
early and provides clear remediation guidance.

### The Solution

The agent-toolkit provides a **three-layer security review system**:

| Layer | What It Does | Automation Level |
|-------|-------------|-----------------|
| **Skill** (`review-code-report`) | Deep code analysis + scanning engine | Manual — you run it |
| **Workflows** (`security-code-report/*`) | Pre-packaged commands that orchestrate the skill | Semi-automated — one command |
| **Agent** (`security-report-agent`) | Autonomous scanner that monitors repos on a schedule | Fully automated — runs continuously |

Each layer builds on the previous one. You can use any layer independently or
combine them.

### What It Catches

| Scanner | What It Finds | Example |
|---------|--------------|---------|
| **grype** (bd-scan) | Dependency CVEs with fix versions | CVE-2024-45337 in `golang.org/x/crypto` — fix: upgrade to v0.31.0 |
| **checkov** (prisma-scan) | IaC misconfigurations, secrets, compliance | CKV_DOCKER_3: Dockerfile user not set to non-root |
| **SAST & Linters** | Static logic flaws, unsafe functions, code quality | `govulncheck`: Unsafe call to `html/template` / `golangci-lint`: Unhandled error |
| **Code analysis** | Hardcoded secrets, injection patterns, unsafe functions | AWS access key found in `config.go` line 42 |

---

## 1. Context and Prerequisites

### Security & Privacy (100% Local Scanning)

Before starting, it is important to understand that both **grype** and **checkov** operate **100% locally**. 
- They do not require an account, API keys, or authentication to third-party scanning providers.
- Your proprietary source code and dependency lists **never leave the local filesystem**. 
- Grype downloads a public SQLite CVE database to cross-reference offline.
- Checkov uses bundled Python/YAML policies to evaluate your code locally.

### Deployment Modes: Agent vs CI/CD (GitHub Actions)

This toolkit can be run in two distinct modes:

| Feature | Dependabot | Security Report Agent | GitHub Actions (CI/CD) |
|---------|------------|-----------------------|------------------------|
| **Trigger** | Time-based / Post-merge | Time-based polling (`run_agent.py` every 60m) | Event-based (push, PR open) |
| **Compute** | GitHub-hosted | Dedicated VM, container, or your laptop | Ephemeral GitHub runners |
| **Checkout** | Internal to GitHub | Agent clones via API | Runner uses `actions/checkout` |
| **Scope** | Dependencies only | Dependencies + **IaC + Secrets** | Dependencies + IaC + Secrets |
| **Auto-Fix PRs**| 1 PR per vulnerable package | **1 unified PR** for all packages | Typically No |
| **PR Comments** | No (opens new PRs) | Yes (posts inline on developer PRs) | Yes (or fails the build) |
| **State** | Stateless | Maintains `state.json` | Stateless |

This guide focuses on the **Autonomous Agent** mode.

---

## 2. Concepts: Skill vs Workflow vs Agent

### What Is a Skill?

A **Skill** is a self-contained capability with its own code, documentation,
and supporting files. Think of it as a **tool in your toolbox**.

- **Location:** `skills/review-code-report/`
- **Key files:**
  - `SKILL.md` — Instructions for AI models (Windsurf/Devin read this)
  - `README.md` — Human documentation
  - `scripts/run_review.py` — The Python analysis engine
  - `scripts/run_workflow.py` — Workflow runner that orchestrates everything
- **How to invoke:**
  - Windsurf: `@review-code-report scan DCM/my-repo`
  - CLI: `python3 scripts/run_review.py --org DCM --repo my-repo --clone`

**The `review-code-report` skill** is the core engine. It contains the
`GrypeScanner` and `CheckovScanner` classes, the `CodeReviewAnalyzer` for deep
code analysis, and the report generation logic. Everything else (workflows,
agent) builds on top of this skill.

### What Is a Workflow?

A **Workflow** is a pre-packaged sequence of steps that orchestrates one or more
skills. Think of it as a **recipe** — it tells you exactly what to do in order.

- **Location:** `workflows/security-code-report/`
- **Available workflows:**

| Workflow | What It Does | When to Use |
|----------|-------------|-------------|
| `review-scan` | Full clone + grype + checkov + report generation | Default choice — complete security scan |
| `review-code` | GitHub API-only analysis (no local scanning) | Quick review without installing scan tools |
| `review-local` | Scan an already-cloned local repository | When you already have the code checked out |
| `install-scan-tools` | Install grype and checkov | First-time setup or CI/CD environments |

**Key difference from a Skill:** A workflow is a one-shot runbook. It tells you
*what commands to run in what order*. The skill contains the *actual logic*.

### What Is an Agent?

An **Agent** is an autonomous assistant that combines skills and workflows,
runs on a schedule, and takes action — with human-in-the-loop guardrails.
Think of it as a **team member who works 24/7**.

- **Location:** `agents/security-report-agent/`
- **Key files:**
  - `agent.yaml` — Metadata, skills, workflows, guardrails
  - `config.yaml` — Runtime configuration (repos, schedule, thresholds)
  - `AGENT.md` — Instructions for LLM orchestrators (Windsurf/Devin read this)
  - `scripts/run_agent.py` — The autonomous scanner script (~1200 lines)

**What makes the agent different:**

| Feature | Skill / Workflow | Agent |
|---------|-----------------|-------|
| Runs on a schedule | No | Yes (every N minutes) |
| Monitors PRs automatically | No | Yes (open PRs only) |
| Posts comments on PRs | No | Yes (severity-grouped findings) |
| Creates fix PRs | No | Yes (one unified PR per repo) |
| Tracks what it already scanned | No | Yes (state file) |
| Requires human approval | N/A | Always (never auto-merges) |

### How They Fit Together

```mermaid
flowchart TD
    subgraph Agent Layer
        A["security-report-agent\n(autonomous scanner)"]
    end
    
    subgraph Workflow Layer ["Workflows (security-code-report)"]
        B[review-scan]
        C[review-code]
        D[review-local]
        E[install-tools]
    end
    
    subgraph Skill Layer
        F["Skill (review-code-report)"]
        G[GrypeScanner]
        H[CheckovScanner]
        I[CodeReviewAnalyzer]
    end
    
    A --> B & C & D & E
    B & C & D & E --> F
    F --- G & H & I
```

The **Skill** is the engine. **Workflows** orchestrate it. The **Agent** runs
workflows autonomously on a schedule.

---

## 3. Architecture Overview

### Data Flow

```mermaid
flowchart TD
    GH[(GitHub Enterprise\neos2git.cec.lab.emc.com)]
    
    subgraph P1[Phase 1: PR Monitoring]
        direction TB
        A1[List open PRs]
        A1A{Smart Trigger:\nCode/Deps changed?}
        A2[Clone each PR branch]
        A2A[Delta Scanning:\nIdentify Modified Files]
        A3[Run grype, checkov, SAST/Linters]
        A4[Fingerprint Deduplication]
        A5[Post Developer-Centric Comment\nwith Suggested Changes]
        A6[Save scan results as JSON]
        
        A1 --> A1A
        A1A -- Yes --> A2 --> A2A --> A3 --> A4 --> A5 --> A6
        A1A -- No --> Skip[Skip Scan]
    end
    
    subgraph P2[Phase 2: Full Repo Scan]
        direction TB
        B1[Invoke run_workflow.py]
        B2[Generate Markdown + JSON reports]
        B3[Fingerprint & Deduplicate]
        B4[Return unique grype findings]
        B1 --> B2 --> B3 --> B4
    end
    
    subgraph P3[Phase 3: Unified Auto-Fix]
        direction TB
        C1[Filter fixable Critical/High CVEs]
        C2[Create ONE branch from default branch]
        C3[Optimistic Remediation:\nMinimal Version Bumps]
        C4[Open ONE unified fix PR]
        C1 --> C2 --> C3 --> C4
    end
    
    GH --> P1
    P1 --> P2
    P2 --> P3
    P3 --> GH
```

### Guardrails (Always Enforced)

- **Never auto-merge** — all fix PRs require human review
- **Never modify protected files** — `*.md`, `Makefile`, `Dockerfile`, `.github/*`
- **Never commit secrets** — tokens and credentials are never logged or committed
- **Severity threshold** — only auto-fix Critical and High findings
- **One fix PR per repo per cycle** — no duplicate or noisy PRs

---

## 4. How the Agent Works Autonomously — Step by Step

This is the **most important section** for understanding the agent. When you
run `python3 scripts/run_agent.py --config config.yaml --once`, here is
**exactly** what happens inside the code, step by step.

### Internal Components

The agent is built from six cooperating classes. Each has a single
responsibility:

```mermaid
flowchart TD
    subgraph run_agent.py
        A["SecurityReportAgent\n(orchestrator)"]
        B["AgentGitHubClient\n(GitHub API calls)"]
        C["AgentState\n(JSON tracker)"]
        D["AutoFixEngine\n(version bump logic)"]
        E["ReportFormatter\n(PR comments, fix PR bodies)"]
    end
    
    subgraph skills/review-code-report
        F["GrypeScanner\n(grype CLI)"]
        G["CheckovScanner\n(checkov CLI)"]
    end
    
    A --> B & C & D & E
    A --> F & G
```

| Component | File | What It Does |
|-----------|------|-------------|
| `SecurityReportAgent` | `run_agent.py:574` | Main orchestrator — runs the scan cycle, calls all other components |
| `AgentGitHubClient` | `run_agent.py:152` | All GitHub API calls — list PRs, clone repos, create branches, update files, create PRs, post comments |
| `AgentState` | `run_agent.py:278` | Reads/writes `state.json` — remembers which PRs were scanned at which SHA, which fix PRs were created |
| `AutoFixEngine` | `run_agent.py:334` | Filters fixable findings, maps ecosystems to dep files, applies regex-based version bumps to `go.mod`, `requirements.txt`, `package.json` |
| `ReportFormatter` | `run_agent.py:417` | Formats severity-grouped PR comments with actionable remediation, and the unified fix PR body with per-file CVE tables |
| `GrypeScanner` | `run_review.py` (imported) | Runs `grype dir:<path> --output json`, parses results into normalized findings |
| `CheckovScanner` | `run_review.py` (imported) | Runs `checkov -d <path> --output json`, parses results into normalized findings |

### Step-by-Step: What Happens When You Trigger the Agent

Below is the exact sequence of events, mapped to the actual code methods.

#### Step 0: Initialization

```
You run:  python3 scripts/run_agent.py --config config.yaml --once
```

1. **`main()`** parses CLI arguments (`--config`, `--once`, `--dry-run`, `--org`, `--repos`)
2. **`load_config()`** reads `config.yaml`, merges it with `DEFAULT_CONFIG` (deep merge)
3. CLI overrides are applied (e.g., `--org DCM` overrides `monitoring.org`)
4. **`SecurityReportAgent.__init__()`** is called:
   - Reads `GITHUB_TOKEN` from environment
   - Creates `AgentGitHubClient` (session with auth headers)
   - Creates `AgentState` (loads `code-review-report/.agent-state/state.json`)
   - Reads `dry_run` flag from guardrails config

```mermaid
flowchart LR
    A[CLI args\n--config\n--once] --> B[load_config\nYAML merge\n+ defaults]
    B --> C[Agent init\nGitHub auth\nState load]
    C --> D[agent.run]
```

#### Step 1: Banner + Pre-flight Checks

**Method:** `agent.banner()` → `agent.preflight()`

The agent prints its banner and validates everything needed to run:

| Check | What It Verifies | Fails If |
|-------|-----------------|----------|
| `GITHUB_TOKEN` | Token env var is set and non-empty | Token missing → exit |
| `git` | `git` binary is on PATH | git missing → exit |
| `grype` | grype is installed (via `GrypeScanner.is_available()`) | Missing → warning only (scans skip grype) |
| `checkov` | checkov is installed (via `CheckovScanner.is_available()`) | Missing → warning only (scans skip checkov) |
| Repos | `monitoring.repos` list is non-empty | Empty → exit |

If all hard requirements pass, it prints the schedule summary and continues.

#### Step 2: Scan Cycle Begins

**Method:** `agent.run_cycle()`

```
════════════════════════════════════════════════════════════════
Scan Cycle — 2026-05-08 10:34:14
════════════════════════════════════════════════════════════════
```

The agent iterates over every repo in `config.monitoring.repos`. For each repo,
it calls `_scan_repo(repo)` which runs the 3 phases in sequence.

#### Step 3 (Phase 1): PR Monitoring

**Method:** `_scan_repo()` → `_get_prs_to_scan()` → `_scan_pr()` for each PR

**3a. Fetch PR list:**

```
GitHub API: GET /repos/{org}/{repo}/pulls?state=all&per_page=50
```

- Filters to `open` PRs only (merged PRs are covered by the main branch scan)
- Each PR is checked against the state file:
  - If `state.json` already has an entry for this PR at the same HEAD SHA → **skip**
  - If the PR is new or the HEAD SHA changed → **scan it**

**3b. For each PR that needs scanning:**

```mermaid
flowchart TD
    subgraph P1["_scan_pr(repo, pr)"]
        direction TB
        1["1. Clone PR branch"]
        2["2. Run grype scan\n→ CVEs (id, sev, package, versions)"]
        3["3. Run checkov scan\n→ IaC (id, sev, type, file, desc)"]
        4["4. Format PR comment\n(Summary, grouped CVEs & IaC)"]
        5["5. Post comment to PR\nvia GitHub API"]
        6["6. Save scan results\n(JSON)"]
        7["7. Mark PR scanned\nin state.json"]
        8["8. Clean up clone"]
        
        1 --> 2 --> 3 --> 4 --> 5 --> 6 --> 7 --> 8
    end
```

**What the PR comment looks like on GitHub:**

```markdown
## Security Scan Report

**Agent:** security-report-agent | **Scanned:** 2026-05-08 10:35 | **Duration:** 12.4s

### Summary

| Severity | Count |
|----------|-------|
| 🔴 Critical | 2 |
| 🟠 High | 8 |
| 🟡 Medium | 5 |
| 🟢 Low | 1 |

**Total Findings:** 16

### Dependency Vulnerabilities (grype)

<details>
<summary>🔴 Critical (2)</summary>

| CVE | Package | Version | Fix | Remediation |
|-----|---------|---------|-----|-------------|
| CVE-2024-45337 | `golang.org/x/crypto` | 0.17.0 | 0.31.0 | Upgrade `golang.org/x/crypto` from 0.17.0 to 0.31.0 in `go.mod`. |

</details>
```

#### Step 4 (Phase 2): Full Repository Scan

**Method:** `_run_full_scan(repo)`

This phase scans the **default branch** (not a PR branch) to get a complete
picture of all vulnerabilities in the repo.

```mermaid
flowchart TD
    subgraph RS["_run_full_scan(repo)"]
        direction TB
        1["1. Locate run_workflow.py"]
        2["2. Subprocess: python3 run_workflow.py\n(clones default branch, runs tools,\ngenerates reports)"]
        3["3. Parse generated JSON report"]
        4["4. Extract grype_findings\n(passed to Phase 3)"]
        5["5. Print summary"]
        
        1 --> 2 --> 3 --> 4 --> 5
    end
```

**Important:** The grype findings from this full scan are what drive the
auto-fix in Phase 3. The agent fixes vulnerabilities found on the default
branch — not on individual PR branches — because the goal is to fix the
**main codebase**.

#### Step 5 (Phase 3): Unified Auto-Fix

**Method:** `_auto_fix_repo(repo, grype_findings)` → `_create_single_fix_pr()`

This is where the agent creates the fix PR. Here is the exact sequence:

```mermaid
flowchart TD
    subgraph AF["_auto_fix_repo(repo, grype_findings)"]
        direction TB
        1["Step 5a: Filter fixable findings\n(has fix_version, severity <= threshold, supported ecosystem)"]
        2["Step 5b: Group by dependency file\n(e.g., go.mod, requirements.txt)"]
        3["Step 5c: Check guardrails\n(skip never_modify, skip duplicate fix PRs in state.json)"]
        4["Step 5d: Create fix branch + apply fixes\n(Calls _create_single_fix_pr)"]
        
        1 --> 2 --> 3 --> 4
    end
```

**Inside `_create_single_fix_pr()` — the detailed fix sequence:**

```mermaid
flowchart TD
    subgraph CS["_create_single_fix_pr"]
        direction TB
        1["1. Get base SHA of default branch"]
        2["2. Create new branch from that SHA\n(e.g., security-fix/all-deps-2026...)"]
        
        subgraph FLoop["3. For EACH dependency file:"]
            direction TB
            3A["a. Fetch file content from branch"]
            3B["b. Apply fixes via AutoFixEngine\n(Regex/JSON version bumps)"]
            3C["c. Commit updated file to branch"]
            3D["d. Track applied findings"]
            3A --> 3B --> 3C --> 3D
        end
        
        4["4. Create unified Pull Request\n(Formatted table with per-file CVE breakdown)"]
        5["5. Record in state.json\n(Prevents duplicates next cycle)"]
        
        1 --> 2 --> FLoop --> 4 --> 5
    end
```

#### Step 6: Cycle Summary + Schedule

**Method:** back in `run_cycle()` and `run()`

```
Cycle Summary
──────────────────────────────────────────────────
  Repos scanned:   1
  Total findings:  254
  Fix PRs created: 1
  Duration:        91.1s

✓ Single cycle complete.
```

- If `--once` was passed → agent exits
- If continuous mode → agent sleeps for `schedule_minutes` (default: 60), then
  starts a new cycle from Step 2

### Complete Lifecycle Diagram

```mermaid
sequenceDiagram
    actor U as YOU
    participant A as AGENT
    participant G as GITHUB
    
    U->>A: python3 run_agent.py --once
    Note over A: Step 0: Load config<br/>Step 1: Pre-flight checks
    
    rect rgb(240, 248, 255)
        Note over A,G: PHASE 1: PR Monitoring
        A->>G: GET /pulls
        G-->>A: List of PRs
        A->>G: git clone PR branch
        Note over A: grype + checkov scan
        A->>G: POST /issues/{pr}/comments
    end
    
    rect rgb(255, 245, 238)
        Note over A,G: PHASE 2: Full Repo Scan
        Note over A: subprocess: run_workflow.py<br/>(clones default branch, scans,<br/>generates reports)
    end
    
    rect rgb(245, 255, 250)
        Note over A,G: PHASE 3: Unified Auto-Fix
        Note over A: Filter fixable CVEs
        A->>G: POST /git/refs (create branch)
        A->>G: GET /contents (dependency files)
        G-->>A: file content
        Note over A: Apply version bumps
        A->>G: PUT /contents (commit fixes)
        A->>G: POST /pulls (create unified PR)
        G-->>A: PR #101 created
    end
    
    A-->>U: ✓ Single cycle complete
    
    Note over U,G: YOU review PR #101 on GitHub<br/>Check diff, run CI, Approve, Merge
```

### State Management: How Duplicates Are Prevented

The agent writes to `code-review-report/.agent-state/state.json` after every
action. Here is what the state file looks like:

```json
{
  "scanned_prs": {
    "dcm-facade-service#92": {
      "head_sha": "9517260e2a8b...",
      "scanned_at": "2026-05-08T10:35:12",
      "findings_count": 29
    },
    "dcm-facade-service#88": {
      "head_sha": "c3f1a2b4d5e6...",
      "scanned_at": "2026-05-08T10:36:44",
      "findings_count": 14
    }
  },
  "fix_prs_created": {
    "dcm-facade-service#0#repo_fix:CVE-2024-45337,CVE-2024-45338": {
      "fix_pr_number": 101,
      "created_at": "2026-05-08T10:37:02"
    }
  },
  "last_full_scan": {
    "dcm-facade-service": "2026-05-08T10:36:50"
  }
}
```

- **`scanned_prs`:** Keyed by `repo#pr_number`. Stores the HEAD SHA at scan
  time. On the next cycle, if the PR's HEAD SHA hasn't changed → skip.
- **`fix_prs_created`:** Keyed by a composite of repo + finding IDs. If the
  same CVEs are found again → skip (no duplicate fix PRs).
- **`last_full_scan`:** Timestamp of the last full repo scan.

To force a re-scan of everything, delete the state file:
```bash
rm -f code-review-report/.agent-state/state.json
```

---

## 5. Prerequisites (One-Time Setup)

### Step 5.1: Verify Your Environment

```bash
# Check Python version (need 3.7+)
python3 --version

# Check git
git --version
```

### Step 5.2: Set GitHub Token

You need a GitHub Enterprise Personal Access Token with `repo` scope:

1. Go to https://eos2git.cec.lab.emc.com/settings/tokens
2. Click **Generate new token**
3. Select scope: `repo` (full control of private repositories)
4. Copy the token

```bash
export GITHUB_TOKEN="ghp_your_token_here"
```

> **Tip:** Add this to your `~/.bashrc` or `~/.zshrc` so it persists across
> terminal sessions.

### Step 5.3: Clone the Agent Toolkit

```bash
git clone https://eos2git.cec.lab.emc.com/DCM/agent-toolkit.git
cd agent-toolkit
```

### Step 5.4: Install Scan Tools

**Option A: Automatic (recommended)**

The workflow runner auto-installs everything:

```bash
cd skills/review-code-report
python3 scripts/run_workflow.py --org DCM --repo dcm-facade-service --preflight-only
```

**Option B: Manual**

```bash
# Install grype (dependency CVE scanner)
curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin

# Install checkov (IaC + secrets scanner)
pip install checkov

# Install Python dependencies
pip install requests urllib3 pyyaml
```

### Step 5.5: Verify Everything

```bash
echo "Python:   $(python3 --version 2>&1)"
echo "git:      $(git --version 2>&1)"
echo "grype:    $(grype version 2>&1 | head -1)"
echo "checkov:  $(checkov --version 2>&1)"
echo "Token:    ${GITHUB_TOKEN:+SET (${#GITHUB_TOKEN} chars)}"
```

Expected output:

```
Python:   Python 3.11.2
git:      git version 2.39.2
grype:    0.82.0
checkov:  3.2.200
Token:    SET (40 chars)
```

---

## 6. Part A: Run the Skill

The **review-code-report** skill is the core engine. Here's how to use it
directly.

### A1: GitHub API Review Only (No Scanning)

This fetches repository data from the GitHub API and performs code pattern
analysis — no grype or checkov needed.

```bash
cd skills/review-code-report

python3 scripts/run_review.py \
  --org DCM \
  --repo dcm-facade-service \
  --no-verify-ssl
```

**What it does:**
1. Connects to GitHub Enterprise
2. Fetches repository files, PRs, commits, contributors
3. Analyzes source files for security patterns (hardcoded secrets, injection, etc.)
4. Scores code quality
5. Generates markdown + JSON reports

**Output location:**
```
code-review-report/DCM/dcm-facade-service/{date}/security-code-report.md
code-review-report/DCM/dcm-facade-service/{date}/security-code-report.json
code-review-report/DCM-summary-report.md
```

### A2: Full Review with Local Scanning

This clones the repository and runs both grype and checkov locally:

```bash
python3 scripts/run_review.py \
  --org DCM \
  --repo dcm-facade-service \
  --clone \
  --no-verify-ssl
```

**What it adds on top of A1:**
- grype scan → dependency CVE table with fix versions
- checkov scan → IaC misconfiguration and secrets findings

### A3: Scan a Local Checkout

If you already have the repository cloned:

```bash
python3 scripts/run_review.py \
  --org DCM \
  --repo dcm-facade-service \
  --scan-path /path/to/your/local/dcm-facade-service \
  --no-verify-ssl
```

### A4: Multiple Repositories

```bash
python3 scripts/run_review.py \
  --org DCM \
  --repos dcm-facade-service,connectivity-reporting-service \
  --clone \
  --no-verify-ssl
```

### Skill Command Reference

| Parameter | Required | Default | Description |
|-----------|----------|---------|-------------|
| `--org` | Yes | — | GitHub organization (e.g., `DCM`) |
| `--repo` | One of repo/repos | — | Single repository name |
| `--repos` | One of repo/repos | — | Comma-separated list of repos |
| `--clone` | No | `false` | Clone and run grype + checkov |
| `--scan-path` | No | — | Path to already-cloned local repo |
| `--no-verify-ssl` | No | `false` | Skip SSL verification (required for GHE) |
| `--no-prs` | No | `false` | Skip PR analysis |
| `--output-dir` | No | `code-review-report` | Where to save reports |
| `--github-url` | No | `https://eos2git.cec.lab.emc.com` | GitHub base URL |

---

## 7. Part B: Run the Workflows

Workflows are pre-packaged commands that orchestrate the skill. They're the
**recommended way** to run scans.

### B1: review-scan (Full Security Scan — Recommended)

This is the most comprehensive workflow. One command does everything:

```bash
cd skills/review-code-report

python3 scripts/run_workflow.py \
  --org DCM \
  --repo dcm-facade-service
```

**What it does (automatically):**
1. Pre-flight checks (Python, git, token)
2. Auto-installs grype if missing
3. Auto-installs checkov if missing
4. Installs Python dependencies if missing
5. Clones the repository (shallow)
6. Runs grype dependency scan
7. Runs checkov IaC + secrets scan
8. Fetches GitHub API data
9. Performs deep security analysis
10. Generates markdown + JSON reports
11. Cleans up cloned repository
12. Displays summary

**Expected output:**
```
╔══════════════════════════════════════════════════════════════╗
║           Review Code Report — Workflow Runner               ║
║    Integrated: bd-scan (grype) + prisma-scan (checkov)       ║
╚══════════════════════════════════════════════════════════════╝

Phase 1: Pre-flight Checks
──────────────────────────────────────────────────
✓ Python 3.11.2
✓ git available
✓ GITHUB_TOKEN is set (40 chars)
✓ grype (bd-scan) — 0.82.0
✓ checkov (prisma-scan) — 3.2.200

Phase 2: Running Code Review + Security Scans
──────────────────────────────────────────────────
Analyzing repository: dcm-facade-service (REAL DATA)
  🔍 Running grype dependency vulnerability scan (bd-scan)...
  🔍 Running checkov IaC + secrets scan (prisma-scan)...
  ✓ Generated report for dcm-facade-service

Phase 3: Report Summary
──────────────────────────────────────────────────
✓ dcm-facade-service:
    Security: 2 Critical, 8 High, 5 Medium, 1 Low
    grype:    16 dependency vulnerabilities
    checkov:  13 IaC/secrets findings

✓ Workflow complete
```

### B2: review-code (API-Only, No Scanning)

Quick review using only GitHub API data — no grype or checkov needed:

```bash
python3 scripts/run_workflow.py \
  --org DCM \
  --repo dcm-facade-service \
  --no-auto-install
```

Or directly:

```bash
python3 scripts/run_review.py \
  --org DCM \
  --repo dcm-facade-service \
  --no-verify-ssl
```

### B3: review-local (Scan Local Checkout)

Scan a repository you've already cloned:

```bash
python3 scripts/run_workflow.py \
  --org DCM \
  --repo dcm-facade-service \
  --scan-path /home/user/repos/dcm-facade-service
```

### B4: install-scan-tools (Setup Only)

Just check and install tools without running a scan:

```bash
python3 scripts/run_workflow.py \
  --org DCM \
  --repo dcm-facade-service \
  --preflight-only
```

Or install manually:

```bash
# grype
curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin

# checkov
pip install checkov
```

### Workflow Comparison

| Workflow | Needs grype/checkov? | Clones repo? | Scans dependencies? | Scans IaC/secrets? |
|----------|---------------------|-------------|--------------------|--------------------|
| `review-scan` | Yes (auto-installs) | Yes | Yes | Yes |
| `review-code` | No | No | No | No |
| `review-local` | Yes (auto-installs) | No (uses your local path) | Yes | Yes |
| `install-scan-tools` | Installs them | No | No | No |

---

## 8. Part C: Run the Agent

The **security-report-agent** is the autonomous layer. It runs on a schedule,
monitors PRs, posts scan comments, and creates fix PRs.

### C1: Single Scan Cycle (Recommended for First Run)

```bash
cd agents/security-report-agent

python3 scripts/run_agent.py --config config.yaml --once
```

**What it does:**
1. Loads `config.yaml` and merges with defaults
2. Runs pre-flight checks (token, git, grype, checkov, repos)
3. For each configured repository:
   - **Phase 1:** Lists PRs, clones each new/updated PR branch, runs grype +
     checkov, posts a scan comment on each PR
   - **Phase 2:** Runs a full repo scan on the default branch via
     `run_workflow.py`
   - **Phase 3:** If fixable Critical/High CVEs found, creates one unified fix
     PR with all dependency upgrades
4. Prints cycle summary and exits

### C2: Dry Run (Safe Testing — No PRs or Comments Created)

```bash
python3 scripts/run_agent.py --config config.yaml --once --dry-run
```

This runs all the scans but **does not**:
- Post any comments on PRs
- Create any fix branches or PRs
- Modify anything on GitHub

Use this to verify the agent works correctly before going live.

### C3: Continuous Monitoring

```bash
python3 scripts/run_agent.py --config config.yaml
```

This runs forever, repeating the scan cycle every `schedule_minutes` (default:
60 minutes). Press `Ctrl+C` to stop.

### C4: Override Repos via CLI

```bash
python3 scripts/run_agent.py \
  --config config.yaml \
  --org DCM \
  --repos dcm-facade-service,connectivity-reporting-service \
  --once
```

### C5: Run with LLM Orchestration (Windsurf / Devin)

Open the project in your AI IDE and prompt:

```
@agent-toolkit/agents/security-report-agent/AGENT.md start the security agent
```

The AI reads `AGENT.md`, verifies prerequisites, runs the Python script, and
summarizes findings. It will alert you when fix PRs need review.

### Agent Configuration

Edit `agents/security-report-agent/config.yaml`:

```yaml
monitoring:
  org: DCM                          # Your GitHub organization
  repos:                            # Repositories to scan
    - dcm-facade-service
    # - connectivity-reporting-service
    # - auto-onboarding-service-dtmi
  schedule_minutes: 60              # Scan every 60 minutes

auto_fix:
  enabled: true                     # Create fix PRs for fixable CVEs
  severity_threshold: High          # Only fix Critical + High

guardrails:
  dry_run: false                    # Set true for safe testing
```

### Expected Agent Output

```
╔══════════════════════════════════════════════════════════════╗
║         Security Report Agent — Autonomous Scanner          ║
║    bd-scan (grype) + prisma-scan (checkov) + Auto-Fix       ║
║    Human-in-the-loop: fix PRs require manual approval       ║
╚══════════════════════════════════════════════════════════════╝

Pre-flight Checks
──────────────────────────────────────────────────
✓ GITHUB_TOKEN is set
✓ git available
✓ grype (bd-scan) available
✓ checkov (prisma-scan) available
✓ Monitoring 1 repo(s): dcm-facade-service

Schedule: every 60 min | Auto-fix: ON | Dry-run: OFF

════════════════════════════════════════════════════════════════
Scan Cycle — 2026-05-08 10:34:14
════════════════════════════════════════════════════════════════

Repository: DCM/dcm-facade-service
────────────────────────────────────────
  📋 9 PR(s) to scan

  🔍 PR #92: build: upgrade Go runtime to 1.26.2
     Branch: 17542-golang-version-upgrade | SHA: 9517260e
     ✓ Cloned branch
     grype: 16 findings
     checkov: 13 findings
     ✓ Posted scan results to PR #92

  📊 Running full repository scan...
  ✓ Full scan: 2C 8H 5M 1L | grype: 16 | checkov: 13
  🔧 7 auto-fixable finding(s) on main
  ✓ Created unified fix PR #101 for 1 files

Cycle Summary
──────────────────────────────────────────────────
  Repos scanned:   1
  Total findings:  254
  Fix PRs created: 1
  Duration:        91.1s

✓ Single cycle complete.
```

---

## 9. Part D: Run Everything Combined

Here is a **complete end-to-end session** showing all three layers in sequence.
Copy and paste these commands to reproduce the full demo.

### Step 1: Setup

```bash
# Navigate to the agent-toolkit
cd agent-toolkit

# Set your token
export GITHUB_TOKEN="your_token_here"
```

### Step 2: Install Tools (Workflow: install-scan-tools)

```bash
cd skills/review-code-report
python3 scripts/run_workflow.py --org DCM --repo dcm-facade-service --preflight-only
```

### Step 3: Run the Skill Directly

```bash
# API-only review (fast, no scanning)
python3 scripts/run_review.py --org DCM --repo dcm-facade-service --no-verify-ssl

# View the report
cat code-review-report/DCM/dcm-facade-service/$(date +%Y-%m-%d)/security-code-report.md | head -100
```

### Step 4: Run the Full Scan Workflow

```bash
# Full clone + grype + checkov scan
python3 scripts/run_workflow.py --org DCM --repo dcm-facade-service

# View the detailed report with scan results
cat code-review-report/DCM/dcm-facade-service/$(date +%Y-%m-%d)/security-code-report.md
```

### Step 5: Run the Agent (Dry Run First)

```bash
cd ../../agents/security-report-agent

# Dry run — see what the agent would do without touching GitHub
python3 scripts/run_agent.py --config config.yaml --once --dry-run
```

### Step 6: Run the Agent (Live)

```bash
# Live run — scans PRs, posts comments, creates fix PRs
python3 scripts/run_agent.py --config config.yaml --once
```

### Step 7: Verify Results on GitHub

1. Open the repository on GitHub Enterprise:
   `https://eos2git.cec.lab.emc.com/DCM/dcm-facade-service/pulls`
2. Check recent PRs for a new **Security Scan Report** comment
3. Look for a new PR titled `security: fix N dependency vulnerabilities`
4. Review the fix PR diff — it should only contain version bumps in dependency
   files (`go.mod`, `requirements.txt`, `package.json`)
5. The fix PR requires **your manual approval** before merging

### Step 8: Review Local Reports

```bash
# Summary report
cat code-review-report/DCM-summary-report.md

# Detailed repo report
cat code-review-report/DCM/dcm-facade-service/$(date +%Y-%m-%d)/security-code-report.md

# JSON (machine-readable)
python3 -m json.tool code-review-report/DCM/dcm-facade-service/$(date +%Y-%m-%d)/security-code-report.json | head -50

# PR scan results
ls code-review-report/DCM/dcm-facade-service/$(date +%Y-%m-%d)/pr-scans/
```

---

## 10. Understanding the Output

### Report Structure

```
code-review-report/
├── DCM-summary-report.md                          # Org-level summary
└── DCM/
    └── dcm-facade-service/
        └── 2026-05-08/
            ├── security-code-report.md             # Full markdown report
            ├── security-code-report.json           # Machine-readable JSON
            └── pr-scans/
                ├── pr-92-scan.json                 # Per-PR scan results
                └── pr-88-scan.json
```

### Markdown Report Sections

| Section | What It Contains |
|---------|-----------------|
| **Executive Summary** | Risk rating (Critical/High/Medium/Low), quality grade, language breakdown |
| **Security Analysis** | Findings from source code pattern matching (hardcoded secrets, injection, etc.) |
| **Dependency Vulnerabilities (grype)** | Table of CVEs grouped by severity with package, version, fix version, description |
| **IaC & Secrets (checkov)** | Table of misconfigurations grouped by severity with check ID, file, remediation |
| **Code Quality Metrics** | Detailed scoring per practice (error handling, testing, docs, etc.) |
| **Pull Requests** | Open PRs with author, branch, labels, status |
| **Recommendations** | Prioritized action items |

### PR Comment Format

Each scanned PR gets a comment with:
- Summary table (Critical / High / Medium / Low counts)
- Collapsible sections per severity level
- For each finding: CVE ID, package, version, fix version, **actionable remediation**
  (e.g., "Upgrade `golang.org/x/crypto` from 0.17.0 to 0.31.0 in `go.mod`")

### Fix PR Format

The unified fix PR contains:
- Per-file breakdown table showing every CVE fixed
- Review checklist (checkboxes for compatibility, tests, changelogs)
- Guardrail verification (only dependency files modified, no auto-merge)

---

## 11. Presenting the Demo

### Recommended Demo Flow (15 minutes)

**Slide 1: The Problem (2 min)**
- Show a real CVE (e.g., CVE-2024-45337 in golang.org/x/crypto)
- Explain: "This vulnerability is in our code right now. Without scanning, we
  wouldn't know."

**Live Demo 1: Run the Skill (3 min)**
```bash
cd skills/review-code-report
python3 scripts/run_review.py --org DCM --repo dcm-facade-service --clone --no-verify-ssl
```
- Show the terminal output
- Open the generated markdown report
- Highlight the grype CVE table and checkov findings

**Live Demo 2: Run the Agent (5 min)**
```bash
cd ../../agents/security-report-agent
python3 scripts/run_agent.py --config config.yaml --once --dry-run
```
- Show the 3-phase cycle (PR monitoring → full scan → auto-fix)
- Show the PR comment format (open a previously scanned PR on GitHub)
- Show the fix PR (open a previously created fix PR on GitHub)

**Slide 2: Architecture (2 min)**
- Show the three-layer diagram (Skill → Workflow → Agent)
- Explain human-in-the-loop guardrails

**Q&A (3 min)**

### Key Talking Points

1. **"We catch vulnerabilities automatically, on every PR."**
2. **"We don't just report — we fix. The agent creates fix PRs with exact
   version bumps."**
3. **"Nothing is auto-merged. A human must review and approve every fix PR."**
4. **"One command to scan. Zero configuration needed beyond the GitHub token."**
5. **"It runs on a schedule — 24/7 monitoring with no manual effort."**

---

## 12. Troubleshooting

### grype: command not found

```bash
curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin
```

### checkov: command not found

```bash
pip install checkov
```

### SSL certificate verify failed

Add `--no-verify-ssl` to the skill command, or set in `config.yaml`:
```yaml
github:
  verify_ssl: false
```

### GITHUB_TOKEN not set

```bash
export GITHUB_TOKEN="ghp_your_token_here"
```

### First grype run is slow

grype downloads a ~200 MB vulnerability database on the first run. Subsequent
runs use the cached database and are much faster.

### Agent says "0 PR(s) to scan"

The agent skips PRs it has already scanned at the same HEAD SHA. Delete the
state file to force a re-scan:

```bash
rm -f agents/security-report-agent/code-review-report/.agent-state/state.json
```

### Permission denied creating fix PR

Your `GITHUB_TOKEN` needs `repo` scope (full control of private repositories).
Regenerate the token with the correct permissions.

---

## 13. FAQ

**Q: Can I run just the skill without the agent?**
A: Yes. See [Part A](#5-part-a-run-the-skill). The skill works independently.

**Q: Can I run the agent without grype or checkov?**
A: Yes. The agent gracefully degrades — it will skip the missing scanner and
only report findings from the available one. But you get the best results with
both installed.

**Q: Will the agent auto-merge fix PRs?**
A: Never. The agent is hard-coded to require human approval. This is a
guardrail that cannot be overridden.

**Q: How do I add more repositories to monitor?**
A: Edit `agents/security-report-agent/config.yaml`:
```yaml
monitoring:
  repos:
    - dcm-facade-service
    - connectivity-reporting-service
    - auto-onboarding-service-dtmi
```

**Q: Can I change the severity threshold for auto-fix?**
A: Yes. In `config.yaml`:
```yaml
auto_fix:
  severity_threshold: Critical    # Only fix Critical (not High)
```

**Q: Does the agent modify my source code?**
A: The agent only modifies dependency manifest files (`go.mod`,
`requirements.txt`, `package.json`) to bump vulnerable versions. It never
touches application source code, Dockerfiles, Makefiles, or documentation.

**Q: Can I use this with public GitHub (github.com)?**
A: Yes. Change the `github.url` in `config.yaml`:
```yaml
github:
  url: https://github.com
  verify_ssl: true
```

**Q: How do I run this in CI/CD (GitHub Actions, Jenkins)?**
A: See the CI/CD integration example in
`agents/security-report-agent/README.md` under "Option C: CI/CD Integration."

---

*Last updated: 2026-05-08*
