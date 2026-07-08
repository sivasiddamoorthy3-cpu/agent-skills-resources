# Skill: Review Code Report

A comprehensive code review skill that analyzes GitHub repositories and pull requests for security vulnerabilities, code quality issues, bugs, performance problems, and integrated scan results from **bd-scan** (grype) and **prisma-scan** (checkov).

## Overview

The `review-code-report` skill performs organization-level code reviews for GitHub Enterprise instances (specifically eos2git.cec.lab.emc.com). It fetches real data from the GitHub API and optionally clones repositories to run local security scans.

**Key capabilities:**
- **GitHub API Analysis**: Repository files, pull requests, commits, contributors, code quality scoring
- **bd-scan Integration** (grype): Dependency vulnerability scanning — CVEs, fix versions, remediation commands
- **prisma-scan Integration** (checkov): IaC misconfiguration and secrets detection — Dockerfile, Kubernetes, hardcoded credentials

## When to Use

- Perform a comprehensive security and code quality audit of an organization's repositories
- Scan dependencies for known CVEs (via grype / bd-scan)
- Detect IaC misconfigurations and hardcoded secrets (via checkov / prisma-scan)
- Review pull requests before merging
- Generate actionable reports with remediation guidance

## Quick Start (Single Command)

The workflow runner handles **everything** — installs missing tools, runs scans, generates reports:

```bash
export GITHUB_TOKEN=your_github_personal_access_token
cd agent-toolkit/skills/review-code-report
python3 scripts/run_workflow.py --org DCM --repo connectivity-reporting-service
```

This single command will:
1. Auto-install grype (bd-scan) and checkov (prisma-scan) if missing
2. Clone the repository and run dependency + IaC + secrets scans
3. Fetch GitHub API data (files, PRs, commits, contributors)
4. Perform deep security analysis (file content pattern matching)
5. Generate comprehensive markdown + JSON reports

### Alternative: Direct Script Usage

```bash
# GitHub API review only (no scanning)
python3 scripts/run_review.py --org DCM --repo connectivity-reporting-service --no-verify-ssl

# Full review with local scanning
python3 scripts/run_review.py --org DCM --repo connectivity-reporting-service --clone --no-verify-ssl
```

## Command-Line Parameters

| Parameter | Required | Default | Description |
|-----------|----------|---------|-------------|
| `--org` | Yes | - | GitHub organization name (e.g., "DCM") |
| `--github-url` | No | https://eos2git.cec.lab.emc.com | GitHub Enterprise base URL |
| `--repo` | No | - | Single repository to review (either --repo or --repos required) |
| `--repos` | No | - | Comma-separated list of specific repositories to review |
| `--no-prs` | No | False | Skip pull request reviews |
| `--output-dir`, `-o` | No | code-review-report | Output directory for reports |
| `--token` | No | $GITHUB_TOKEN | GitHub personal access token |
| `--no-verify-ssl` | No | False | Disable SSL certificate verification (for self-signed certificates) |
| `--clone` | No | False | Clone repos locally and run grype + checkov scans |
| `--scan-path` | No | - | Path to a local repo to scan (skips cloning, enables scanning) |

## Usage Examples

```bash
# Single repo — GitHub API only
python3 scripts/run_review.py --org DCM --repo connectivity-reporting-service --no-verify-ssl

# Single repo — full scan (clone + grype + checkov)
python3 scripts/run_review.py --org DCM --repo connectivity-reporting-service --clone --no-verify-ssl

# Multiple repos — full scan
python3 scripts/run_review.py --org DCM --repos repo1,repo2,repo3 --clone --no-verify-ssl

# Scan an already-cloned local repo
python3 scripts/run_review.py --org DCM --repo my-repo --scan-path /home/user/my-repo --no-verify-ssl

# Skip PR reviews, custom output directory
python3 scripts/run_review.py --org DCM --repo my-repo --clone --no-prs --output-dir my-reports --no-verify-ssl
```

## Integrated Scan Tools

### bd-scan (grype) — Dependency Vulnerability Scanning

When `--clone` or `--scan-path` is used, the script runs [grype](https://github.com/anchore/grype) locally to scan for:
- **CVEs** in Go, npm, pip, Maven, Ruby, .NET, PHP, Rust dependencies
- **Fix versions** with specific upgrade commands per package manager
- **CVSS scores** and severity ratings
- **License detection** for compliance

**Install:** `curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin`

### prisma-scan (checkov) — IaC & Secrets Scanning

When `--clone` or `--scan-path` is used, the script runs [checkov](https://www.checkov.io/) locally to scan for:
- **Dockerfile misconfigurations** (running as root, no HEALTHCHECK, latest tag)
- **Kubernetes misconfigurations** (no resource limits, privileged containers)
- **Hardcoded secrets** (API keys, passwords, tokens)
- **Remediation guidance** for each finding

**Install:** `pip install checkov`

## Output Format

Reports are generated in a date-stamped directory structure:

```
code-review-report/
├── {Org}-summary-report.md                          # Executive summary with cross-repo metrics
└── {Org}/
    └── {Repo}/
        └── {YYYY-MM-DD}/
            ├── security-code-report.md              # Detailed markdown report
            └── security-code-report.json            # Machine-readable JSON data
```

**Each report includes:**
- **Executive summary** with risk rating (🔴/🟠/🟡/🟢), severity counts, code quality grade
- **Security analysis** with "Why it matters" explanations and **step-by-step fix instructions** per finding
- **Code quality metrics** — detailed scoring breakdown (README, CI/CD, tests, linting, Docker)
- **Language breakdown** from GitHub API
- **Dependency vulnerability scan** (grype / bd-scan) — per-CVE detailed remediation with upgrade commands per package manager
- **IaC & secrets scan** (checkov / prisma-scan) — per-finding fix examples with configuration snippets
- **Pull request details** with author, branch, labels, sensitive file detection
- **Recent commits** and contributors list
- **Prioritized Action Plan** — dynamic, customized to actual findings

## Workflows

### Run Directly (Recommended)

The **workflow runner** (`run_workflow.py`) is the primary entry point. It integrates all dependent skills (bd-scan, prisma-scan) and runs everything in one shot:

```bash
export GITHUB_TOKEN=your_token
cd agent-toolkit/skills/review-code-report

# Full review (auto-installs tools, clones repo, runs grype + checkov + GitHub API)
python3 scripts/run_workflow.py --org DCM --repo connectivity-reporting-service

# Multiple repos
python3 scripts/run_workflow.py --org DCM --repos repo1,repo2,repo3

# Scan already-cloned local repo
python3 scripts/run_workflow.py --org DCM --repo my-repo --scan-path /path/to/local/repo

# Pre-flight check only (verify tools are installed)
python3 scripts/run_workflow.py --org DCM --repo my-repo --preflight-only
```

### Workflow Runner Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `--org` | required | GitHub organization name |
| `--repo` / `--repos` | required | Repository name(s) |
| `--github-url` | eos2git.cec.lab.emc.com | GitHub Enterprise URL |
| `--scan-path` | - | Path to already-cloned local repo (skips cloning) |
| `--output-dir`, `-o` | code-review-report | Output directory |
| `--token` | $GITHUB_TOKEN | GitHub personal access token |
| `--no-auto-install` | false | Skip auto-installation of grype/checkov |
| `--no-prs` | false | Skip pull request reviews |
| `--verify-ssl` | false | Enable SSL verification |
| `--preflight-only` | false | Run pre-flight checks only |

### Available Workflow Guides

Each workflow has detailed step-by-step documentation in `workflow.md` + metadata in `workflow.yaml`:

Workflow guides have been moved to `agent-toolkit/workflows/security-code-report/`:

| Workflow | Directory | Purpose |
|----------|-----------|---------|
| **install-scan-tools** | `workflows/security-code-report/install-scan-tools/` | Manual tool installation (auto-handled by `run_workflow.py`) |
| **review-code** | `workflows/security-code-report/review-code/` | GitHub API-only review — no local scanning |
| **review-scan** | `workflows/security-code-report/review-scan/` | **Full review** — clone + grype + checkov + deep analysis (recommended) |
| **review-local** | `workflows/security-code-report/review-local/` | Scan already-cloned local repo with grype + checkov |

### Verify Output

Reports are generated under `code-review-report/{Org}/{Repo}/{date}/`:

```bash
# Summary report
cat code-review-report/DCM-summary-report.md

# Detailed repo report (risk rating, security findings, quality scoring, CVE tables)
cat code-review-report/DCM/connectivity-reporting-service/2026-04-21/security-code-report.md

# JSON data for programmatic analysis
python3 -m json.tool code-review-report/DCM/connectivity-reporting-service/2026-04-21/security-code-report.json | head -50
```

## Supported Languages

- **Golang** (.go): Detected via go.mod, dependency analysis from go.mod
- **Python** (.py): Dependency analysis from requirements.txt
- **Java** (.java): Dependency analysis from pom.xml/build.gradle
- **JavaScript/TypeScript** (.js/.ts): Dependency analysis from package.json
- **Shell Scripts** (.sh): Security pattern analysis
- **YAML** (.yaml/.yml): Kubernetes manifest scanning via checkov
- **Dockerfile**: Misconfiguration scanning via checkov

## File Structure

```
agent-toolkit/
├── skills/review-code-report/              # Skill directory
│   ├── SKILL.md                            # Agent-facing instructions
│   ├── skill.yaml                          # Catalog metadata
│   ├── README.md                           # This file
│   └── scripts/
│       ├── run_workflow.py                 # Workflow runner (single-command entry point)
│       ├── run_review.py                   # Core analysis engine (GitHub API + grype + checkov)
│       ├── run_review.sh                   # Shell wrapper script
│       └── requirements.txt               # Python dependencies
│
├── workflows/security-code-report/         # Workflow guides (moved here)
│   ├── install-scan-tools/
│   │   ├── workflow.md                     #   Setup & tool installation
│   │   └── workflow.yaml
│   ├── review-code/
│   │   ├── workflow.md                     #   GitHub API-only review
│   │   └── workflow.yaml
│   ├── review-scan/
│   │   ├── workflow.md                     #   Full scan review (recommended)
│   │   └── workflow.yaml
│   └── review-local/
│       ├── workflow.md                     #   Local repo scan
│       └── workflow.yaml
│
└── code-review-report/                     # Generated output (example)
    ├── DCM-summary-report.md               # Org-level summary
    └── DCM/
        └── my-repo/
            └── 2026-04-21/
                ├── security-code-report.md  # Detailed markdown report
                └── security-code-report.json # Machine-readable JSON
```

## Prerequisites

- **Python 3.7+** with pip
- **Git** for cloning repositories
- **GITHUB_TOKEN** environment variable for GitHub API access
- **grype** (optional) for bd-scan dependency scanning
- **checkov** (optional) for prisma-scan IaC/secrets scanning
- Network connectivity to GitHub Enterprise instance

## Limitations

- grype and checkov must be installed locally for scan features (gracefully skipped if not installed)
- grype first-run downloads ~200MB vulnerability database
- Large repositories may take longer to clone and scan (5 min timeout per tool)
- Rate limiting applies to GitHub API calls
- Memory leak detection requires runtime analysis tools
- Some vulnerabilities may only be detectable through dynamic analysis

## Autonomous Agent

For **continuous, automated** security monitoring across repositories and PRs, use
the [**security-report-agent**](../../agents/security-report-agent/). The agent:

- Monitors all PRs (open + merged) on a configurable schedule
- Scans each PR with grype + checkov and posts scan results as a PR comment
- Auto-fixes dependency vulnerabilities by creating fix PRs (human approval required)
- Generates full repository reports using this skill's `run_workflow.py`

See the [agent README](../../agents/security-report-agent/README.md) for setup and configuration.

## Best Practices

1. **Use `--clone` for full coverage**: Combines GitHub API data with local scanning for the most comprehensive results
2. **Install both grype and checkov**: The script gracefully handles missing tools but provides better coverage with both
3. **Run Regular Reviews**: Schedule periodic reviews to catch new vulnerabilities early — or use the `security-report-agent` for automation
4. **Prioritize by Severity**: Address Critical and High findings first
5. **Track Progress**: Compare reports over time to measure remediation progress
6. **Use `--no-verify-ssl`**: Required for GitHub Enterprise instances with self-signed certificates

## Version History

- **2.1.0** (2026-04-21): Restructured workflows and report output
  - Moved workflows to `agent-toolkit/workflows/security-code-report/`
  - Changed report output to `code-review-report/{Org}/{Repo}/{date}/security-code-report.{md,json}`
  - Unified `scan_configs` in JSON report: `bd_scan` (grype) and `prisma_scan` (checkov) — no duplicate keys
  - `scan_configs` now reflects scans that actually ran, not just config files found in the repo
  - Grouped grype and checkov findings by severity (Critical/High/Medium/Low) in the report
  - Removed arbitrary limits on number of findings displayed in the report
  - Added detailed "Why it matters" explanations and step-by-step fix instructions per finding
  - Added per-package-manager upgrade commands for grype findings (Go, Python, npm, Maven, Ruby)
  - Added detailed IaC/secrets fix examples for checkov findings (Dockerfile, K8s, secrets)
  - Added sensitive file detection with specific remediation steps (7 patterns)
  - Replaced static recommendations with dynamic Prioritized Action Plan
  - Added risk rating to executive summary (🔴 CRITICAL / 🟠 HIGH / 🟡 MEDIUM / 🟢 LOW)
  - Enhanced summary report with per-repo key actions and grype/checkov columns
  - Updated SKILL.md, README.md, all workflow.md files with new paths and examples

- **2.0.0** (2026-04-21): Integrated bd-scan (grype) and prisma-scan (checkov) scanning
  - Added `GrypeScanner` class for local dependency vulnerability scanning
  - Added `CheckovScanner` class for IaC misconfiguration and secrets detection
  - Added `--clone` flag to auto-clone repos and run local scans
  - Added `--scan-path` flag for scanning already-cloned repositories
  - Reports now include grype CVE tables and checkov finding tables
  - Summary report shows aggregated scan findings across repositories
  - Created 4 structured workflows (OCP-style `workflow.md` + `workflow.yaml`)
  - Version bumped to 2.0.0

- **1.2.0** (2026-04-20): Added SSL certificate verification bypass for GitHub Enterprise
  - Added `--no-verify-ssl` flag to disable SSL certificate verification

- **1.1.0** (2026-04-20): Updated to use real GitHub API calls instead of simulated data
  - Replaced simulated data generation with actual GitHub API integration

- **1.0.0** (2026-04-15): Initial release with support for GitHub Enterprise

## Related Skills

- **[bd-scan](../bd-scan/)** — Standalone dependency vulnerability scanning via grype
- **[prisma-scan](../prisma-scan/)** — Standalone IaC and secrets scanning via checkov
- **[code-review](../code-review/)** — Interactive code review skill
