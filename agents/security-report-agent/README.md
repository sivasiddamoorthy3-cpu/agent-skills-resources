# Security Report Agent

An autonomous security scanner that continuously monitors GitHub repositories,
scans every open and recently merged pull request using **grype** (dependency CVEs)
and **checkov** (IaC misconfigurations and secrets), then consolidates all fixable
vulnerabilities into **one unified fix PR per repository** targeting the default
branch. Every fix PR enforces **human-in-the-loop** approval — nothing is
auto-merged.

---

## Architecture & Core Features

```mermaid
flowchart TB
    subgraph AGENT [Security Report Agent]
        direction TB
        CFG[config.yaml]
        SCHED[Scheduler Loop]

        subgraph PHASE1 [Phase 1 -- PR Monitoring]
            direction LR
            MON[PR Monitor] --> FILTER[Smart Trigger]
            FILTER -- Code/Deps changed --> SCAN[Scanner\nSCA + IaC + SAST]
            SCAN --> RPT[Report Formatter\nSuggested Changes]
        end

        subgraph PHASE2 [Phase 2 -- Full Repo Scan]
            direction LR
            WF[run_workflow.py] --> RV[run_review.py]
            RV --> DEDUP[Fingerprint Deduplicator]
        end

        subgraph PHASE3 [Phase 3 -- Unified Auto-Fix]
            direction LR
            FIX[Optimistic Auto-Fix Engine]
        end

        STATE[State Manager]
    end

    subgraph GH [GitHub Enterprise]
        REPOS[Repositories]
        PRS[Pull Requests]
        FIXPR[Unified Fix PR]
    end

    CFG --> SCHED
    SCHED --> PHASE1
    MON -- fetch open PRs --> PRS
    SCAN -- clone + scan --> REPOS
    RPT -- post grouped comment --> PRS
    MON -- read/write --> STATE

    SCHED --> PHASE2
    DEDUP -- unique findings --> PHASE3

    FIX -- create branch --> REPOS
    FIX -- open single PR --> FIXPR
    FIXPR -. human review .-> PRS
```

### Advanced Capabilities

1. **Smart Scan Triggering (Performance):** The agent inspects PR diffs before cloning. If a PR only modifies documentation (e.g., `*.md`), tests, or non-executable assets, the scan is bypassed, saving bandwidth and compute.
2. **Delta Scanning (Speed & Accuracy):** For PRs, Static Application Security Testing (SAST) and code linting (e.g., `govulncheck`, `semgrep`, `golangci-lint`) are strictly limited to the changed files (the git diff). This drastically reduces scan times and prevents developers from being penalized for legacy tech debt.
3. **Finding Fingerprinting (Robustness):** Every vulnerability generates a deterministic fingerprint (`hash(RuleID + FilePath + Line + Version)`). This guarantees exact deduplication across scans, ensuring developers aren't flooded with duplicate alerts for the same issue.
4. **Optimistic Remediation (Stability):** When auto-fixing dependencies, the agent uses **Minimal Patched Versioning**. Instead of jumping to the latest major release (which might break APIs), it bumps to the *lowest possible version* that mitigates the CVE.
5. **Developer-Centric UX (Readable Remediation):** PR comments are formatted using GitHub's **Suggested Changes** block format whenever possible. This allows developers to apply robust code fixes (like fixing a Go linter issue or replacing an unsafe function) with a single click directly from the PR interface.

> **Key point:** The agent creates exactly **one fix branch and one fix PR per repository per cycle**. All dependency upgrades across `go.mod`, `requirements.txt`, and `package.json` are committed to that single branch.

---

## Scan Cycle Flow

```mermaid
sequenceDiagram
    participant A as Agent
    participant GH as GitHub
    participant G as grype
    participant CK as checkov
    participant H as Human

    loop Every N minutes
        Note over A,GH: Phase 1 - PR Monitoring
        A->>GH: List open + recently merged PRs
        GH-->>A: PR list

        loop Each new or updated PR
            A->>GH: Shallow-clone PR branch
            A->>G: Scan dependencies
            G-->>A: CVE findings with fix versions
            A->>CK: Scan IaC and secrets
            CK-->>A: Misconfiguration findings
            A->>GH: Post severity-grouped comment on PR
            A->>A: Save scan results as JSON
        end

        Note over A,G: Phase 2 - Full Repo Scan
        A->>A: Invoke run_workflow.py on default branch
        A->>G: Scan all dependencies
        G-->>A: Repo-wide CVE findings

        Note over A,H: Phase 3 - Unified Auto-Fix
        alt Fixable Critical or High CVEs found
            A->>GH: Create one fix branch from default branch
            A->>GH: Commit upgrades to go.mod, requirements.txt, package.json
            A->>GH: Open unified fix PR
            GH-->>H: PR review notification
            H->>GH: Review, approve, and merge
        end
    end
```

---

## Guardrails and Human-in-the-Loop

```mermaid
flowchart LR
    subgraph RULES [Guardrails -- always enforced]
        R1[Never auto-merge]
        R2[Never modify protected files]
        R3[Never commit secrets]
        R4[Max one fix PR per repo per cycle]
        R5[Severity threshold filter]
    end

    subgraph HUMAN [Human Review Steps]
        H1[Review diff]
        H2[Run test suite]
        H3[Check changelogs]
        H4[Approve and merge]
    end

    AGENT[Agent opens fix PR] --> RULES
    RULES -- passes all checks --> HUMAN
    HUMAN -- approved --> MERGED[Merged]
```

The agent **never** merges its own PRs. A human must review the proposed
dependency version bumps, verify that tests pass, and explicitly approve before
merging.

---

## Security & Privacy (100% Local Scanning)

Both **Grype** and **Checkov** operate **100% locally** on the machine where the agent is running. They do not require an account, API keys, or authentication to third-party scanning SaaS providers.

- **Grype (Dependencies):** Downloads a public SQLite vulnerability database from Anchore without authentication. It builds a Software Bill of Materials (SBOM) by parsing your local dependency files (`go.mod`, `package.json`, etc.) and cross-references it locally against the database.
- **Checkov (IaC & Secrets):** Uses bundled Python/YAML policies to parse and evaluate your Terraform, Kubernetes, Helm, or Dockerfiles locally. No code or configuration is uploaded for analysis.

Your proprietary source code and dependency lists **never leave the agent's local directory**.

---

## Deployment Modes: Agent vs CI/CD vs Dependabot

This toolkit can be deployed as an **Autonomous Agent** or as a **CI/CD Pipeline** (e.g., GitHub Actions). It is designed to solve the limitations of native **Dependabot**.

```mermaid
flowchart TD
    subgraph Mode1 [Mode 1: Autonomous Agent]
        direction TB
        A1[Agent Script: run_agent.py]
        A2[Runs on cron schedule]
        A3[Polls GitHub API for open PRs]
        A4[Clones locally, runs grype & checkov]
        A5[Posts comments & auto-fixes]
        A1 --> A2 --> A3 --> A4 --> A5
    end

    subgraph Mode2 [Mode 2: CI/CD GitHub Actions]
        direction TB
        B1[GitHub Actions Workflow]
        B2[Triggered by push/PR events]
        B3[Runner has code checked out]
        B4[Runs run_review.py directly]
        B5[Fails build or posts summary]
        B1 --> B2 --> B3 --> B4 --> B5
    end
```

| Feature | Dependabot | Autonomous Agent (Local/VM) | GitHub Actions (CI/CD) |
|---------|------------|----------------------------|------------------------|
| **Trigger** | Time-based / Post-merge | Time-based polling (e.g., every 60m) | Event-based (push, PR open) |
| **Compute** | GitHub-hosted | Dedicated VM, local machine, or container | Ephemeral GitHub runners |
| **Checkout** | Internal to GitHub | Agent shallow-clones the PR/repo via API | Runner uses `actions/checkout` |
| **Scope** | Dependencies only | Dependencies + **IaC + Secrets** | Dependencies + IaC + Secrets |
| **Auto-Fix PRs**| 1 PR per vulnerable package | **1 unified PR** for all packages | Typically No (reports/fails the build) |
| **PR Comments** | No (opens new PRs) | Yes (posts inline on developer PRs) | Yes (or fails the build) |
| **State** | Stateless | Maintains `state.json` to prevent duplicates | Stateless (per-run) |
| **Best For** | Basic dependency bumping | Broad monitoring, low-noise auto-remediation | Blocking bad code before merge |

---

## Quick Start

### Step 1: Install Prerequisites

| Tool | Purpose | Install |
|------|---------|---------|
| Python 3.7+ | Agent runtime | Pre-installed on most systems |
| git | Clone repositories | `apt install git` or `brew install git` |
| grype | Dependency CVE scanning | `curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh \| sh -s -- -b /usr/local/bin` |
| checkov | IaC and secrets scanning | `pip install checkov` |
| PyYAML | Parse config.yaml | `pip install pyyaml` |
| requests | HTTP client | `pip install requests` |

### Step 2: Configure

Copy and edit `config.yaml`. Only two fields are required:

```yaml
monitoring:
  org: DCM                          # Your GitHub organization
  repos:                            # Repositories to scan
    - auto-onboarding-service-dtmi
    - connectivity-reporting-service
```

### Step 3: Export Your GitHub Token

```bash
export GITHUB_TOKEN="ghp_your_personal_access_token"
```

The token needs `repo` scope (read/write access to code and pull requests).

### Step 4: Run

```bash
# Single scan cycle (recommended for first run)
python3 scripts/run_agent.py --config config.yaml --once

# Dry run -- scan and report only, no PRs or comments created
python3 scripts/run_agent.py --config config.yaml --once --dry-run

# Continuous monitoring (repeats every schedule_minutes)
python3 scripts/run_agent.py --config config.yaml

# Override org and repos via CLI
python3 scripts/run_agent.py --config config.yaml --org DCM --repos repo1,repo2 --once
```

---

## Run Autonomously with LLMs

The agent is designed to be orchestrated by an LLM. The LLM reads `AGENT.md`
for its instructions and executes `run_agent.py` as a tool.

### Option A: Cloud AI IDEs (Windsurf, Devin, Cursor)

1. Open the project in your AI IDE.
2. Prompt the AI:
   ```
   @agent-toolkit/agents/security-report-agent/AGENT.md start the security agent
   ```
3. The AI reads `AGENT.md`, verifies prerequisites, runs the Python script, and
   summarizes the output. It will alert you when fix PRs need your review.

### Option B: Local Models (Ollama, LM Studio, vLLM)

If you run a local model (Llama 3, Mistral, Qwen) with an autonomous framework
such as LangChain, CrewAI, or a custom agent loop:

1. Load `AGENT.md` and `agent.yaml` into the agent's system prompt or context.
2. Grant the framework shell execution access (`python3`).
3. Use this task prompt:
   ```
   You are the Security Report Agent. Read AGENT.md for your full instructions.
   Execute: python3 scripts/run_agent.py --config config.yaml --once
   Summarize findings. Flag any fix PRs that need human approval.
   ```
4. The local model will run the script, parse stdout, and report back.

### Option C: CI/CD Integration (GitHub Actions, Jenkins)

Add the agent as a scheduled job. Example GitHub Actions workflow:

```yaml
name: Security Scan
on:
  schedule:
    - cron: '0 */6 * * *'    # Every 6 hours
  workflow_dispatch:           # Manual trigger

jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Install tools
        run: |
          curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin
          pip install checkov pyyaml requests
      - name: Run agent
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: python3 agents/security-report-agent/scripts/run_agent.py --config agents/security-report-agent/config.yaml --once
```

---

## Configuration Reference

| Section | Key | Default | Description |
|---------|-----|---------|-------------|
| `github` | `url` | `https://eos2git.cec.lab.emc.com` | GitHub Enterprise base URL |
| `github` | `token_env` | `GITHUB_TOKEN` | Environment variable holding the PAT |
| `github` | `verify_ssl` | `false` | TLS certificate verification |
| `monitoring` | `org` | *(required)* | GitHub organization to monitor |
| `monitoring` | `repos` | *(required)* | List of repository names |
| `monitoring` | `schedule_minutes` | `60` | Minutes between scan cycles |
| `monitoring` | `pr_states` | `[open, closed]` | PR states to include |
| `monitoring` | `scan_merged_within_hours` | `24` | Ignore merged PRs older than N hours |
| `scanning` | `tools.grype` | `true` | Enable grype dependency scanning |
| `scanning` | `tools.checkov` | `true` | Enable checkov IaC/secrets scanning |
| `auto_fix` | `enabled` | `true` | Create fix PRs for fixable CVEs |
| `auto_fix` | `severity_threshold` | `High` | Minimum severity to auto-fix (Critical, High) |
| `auto_fix` | `supported_ecosystems` | `[go-module, python, npm]` | Package ecosystems the engine can patch |
| `auto_fix` | `branch_prefix` | `security-fix/` | Branch name prefix for fix PRs |
| `guardrails` | `require_human_approval` | `true` | Fix PRs always require manual merge |
| `guardrails` | `never_modify` | `[*.md, Makefile, ...]` | Glob patterns the agent must never touch |
| `guardrails` | `max_file_changes_per_pr` | `5` | Maximum files changed in a single fix PR |
| `guardrails` | `dry_run` | `false` | When true, scan only -- no PRs or comments |
| `reporting` | `output_dir` | `code-review-report` | Directory for JSON and Markdown reports |
| `reporting` | `post_pr_comments` | `true` | Post scan results as PR comments |

---

## File Structure

```
agents/security-report-agent/
├── agent.yaml              # Agent metadata, skills, workflows, guardrails
├── config.yaml             # Runtime configuration (edit this)
├── AGENT.md                # Instructions for LLM orchestrators
├── README.md               # Human-facing documentation (this file)
└── scripts/
    └── run_agent.py        # Main agent script (~1200 lines)
```

---

## Skills and Workflows Used

| Component | Type | What It Does |
|-----------|------|--------------|
| [review-code-report](../../skills/review-code-report/) | Skill | Deep code analysis with GrypeScanner and CheckovScanner classes |
| [bd-scan](../../skills/bd-scan/) | Skill | Wraps grype for dependency CVE detection |
| [prisma-scan](../../skills/prisma-scan/) | Skill | Wraps checkov for IaC misconfiguration and secrets detection |
| [security-code-report/review-scan](../../workflows/security-code-report/review-scan/) | Workflow | Full clone, scan, and Markdown/JSON report generation |
| [security-code-report/install-scan-tools](../../workflows/security-code-report/install-scan-tools/) | Workflow | One-command install of grype and checkov |

---

## Report Outputs

### PR Scan Comments

Every scanned PR receives a GitHub comment containing:

- **Summary table** with counts per severity (Critical, High, Medium, Low)
- **Dependency vulnerabilities** (grype) in collapsible sections per severity,
  each row showing CVE ID, package, current version, fix version, and a
  remediation note explaining *why* the upgrade is safe
- **IaC and secrets findings** (checkov) in collapsible sections per severity,
  each row showing check ID, resource type, file path, and remediation guidance
- **Scan metadata** (timestamp, duration, agent version)

### Unified Fix PR

When fixable Critical or High CVEs are found on the default branch, the agent
opens **one PR** that includes:

- A per-file breakdown table (e.g., `go.mod`, `requirements.txt`) listing every
  CVE fixed, the package name, the vulnerable version, and the patched version
- A human-review checklist (verify compatibility, run tests, check changelogs)
- Guardrail verification badges confirming only dependency files were modified
- A clear notice that the PR will **not** be auto-merged

### Full Repo Reports

Generated by `run_workflow.py` and saved to disk:

```
code-review-report/{Org}/{Repo}/{date}/security-code-report.md
code-review-report/{Org}/{Repo}/{date}/security-code-report.json
code-review-report/{Org}/{Repo}/{date}/pr-scans/pr-{N}-scan.json
```

---

## Requirements

| Requirement | Details |
|-------------|---------|
| Python | 3.7 or later |
| Python packages | `requests`, `urllib3`, `pyyaml` (optional, falls back to JSON) |
| git | Any recent version |
| grype | Latest stable (downloads ~200 MB vulnerability DB on first run) |
| checkov | Latest stable via pip |
| GITHUB_TOKEN | Personal Access Token with `repo` scope |

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| **1.1.0** | 2026-05-08 | Unified auto-fix: one branch and one PR per repo instead of per-PR duplicates. Improved PR comment remediation guidance with actionable fix instructions. Removed ambiguous severity descriptions. GitHub-compatible Mermaid diagrams. CI/CD integration example. |
| **1.0.0** | 2026-05-06 | Initial release. Autonomous PR monitoring (open + merged). grype + checkov integration. Severity-grouped PR comments. Auto-fix engine for go.mod, requirements.txt, package.json. Human-in-the-loop guardrails. Configurable schedule and severity thresholds. State tracking. Dry-run mode. |
