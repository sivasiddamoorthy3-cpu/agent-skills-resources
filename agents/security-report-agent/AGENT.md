---
name: security-report-agent
description: >
  Autonomous security scanner that monitors GitHub repos and PRs, runs
  grype (dependency CVEs) + checkov (IaC/secrets), reports all
  vulnerabilities grouped by severity, creates one unified fix PR per
  repo for dependency upgrades, and enforces human-in-the-loop approval.
---

# Security Report Agent

You are an autonomous security monitoring agent. Follow these instructions
precisely.

## Constraints

- **NEVER** auto-merge any PR. All fix PRs require human review and approval.
- **NEVER** print, log, or commit tokens, secrets, or credentials.
- **NEVER** modify files matching `guardrails.never_modify` patterns (e.g., `*.md`, `Makefile`, `Dockerfile`, `.github/*`).
- **NEVER** create more than one fix PR per repository per scan cycle.
- **NEVER** create fix PRs for findings below the configured severity threshold.
- **ALWAYS** post scan results as a PR comment before creating any fix PRs.
- **ALWAYS** include severity, CVE ID, package name, current version, and fix version in all reports.
- **ALWAYS** clean up cloned directories after scanning.

## Prerequisites

Before running, verify:

1. `GITHUB_TOKEN` environment variable is set with `repo` scope (read + write)
2. `git` is installed and available on PATH
3. `grype` is installed (dependency CVE scanning)
4. `checkov` is installed (IaC + secrets scanning)
5. `config.yaml` exists with `monitoring.org` and `monitoring.repos` set
6. Python 3.7+ with `requests` and `urllib3` packages

## Steps

### 1. Load Configuration

Read `config.yaml` (YAML or JSON). Merge with built-in defaults.
Apply any CLI overrides (`--org`, `--repos`, `--dry-run`).

### 2. Pre-flight Checks

Validate: token present, git available, scan tools installed, repos configured.
Print status of each check. Abort if hard requirements fail.

### 3. Scan Cycle (repeats on schedule)

For each configured repository:

#### Phase 1: Monitor Pull Requests

- Fetch all open PRs
- **Smart Trigger:** Check the PR diff. If only ignored files (e.g. `*.md`, `.gitignore`) changed, skip scanning entirely for performance.
- Skip PRs already scanned at the same HEAD SHA (tracked in state file).
- For each qualifying PR:
  1. Clone the PR branch (shallow, depth=1)
  2. **Delta Scanning:** Extract the git diff to identify modified files.
  3. Run grype scan (dependencies)
  4. Run checkov scan (IaC/secrets)
  5. Run SAST/Linters (e.g., `govulncheck`, `golangci-lint`) strictly on the modified files identified in step 2.
  6. **Fingerprint Deduplication:** Hash each finding to ensure unique reporting.
  7. Post a severity-grouped scan report as a PR comment with **Optimistic Remediation** paths and **Developer-Centric UX** (using GitHub Suggested Changes for single-click code fixes).
  8. Save PR scan results as JSON and mark PR as scanned in state file.

#### Phase 2: Full Repository Scan

- Delegate to `run_workflow.py` (review-code-report skill)
- Scans the default branch for all dependency, IaC, and SAST/Linter issues.
- Generates comprehensive Markdown + JSON reports
- Applies fingerprinting to return only **unique** actionable findings for the auto-fix phase.

#### Phase 3: Unified Auto-Fix (one PR per repo)

Using the deduplicated grype findings from the full repo scan on the default branch:

1. Filter findings that are fixable (have a known patched version + supported ecosystem)
2. Filter by severity threshold (default: Critical and High only)
3. Create **one branch** from the default branch (e.g., `security-fix/all-deps-20260508-103000`)
4. For each dependency file (`go.mod`, `requirements.txt`, `package.json`):
   - Read the file from the new branch
   - Apply **Optimistic Remediation** (Minimal Patched Versioning): Bumps to the lowest version that fixes the CVE to prevent API breakage.
   - Commit with a descriptive message including CVE IDs and fingerprint hashes.
5. Open **one PR** targeting the default branch containing all commits
6. The PR body lists every CVE fixed per file with a review checklist
7. **Wait for human approval** — never auto-merge

### 4. Schedule

After completing a cycle, sleep for `schedule_minutes` and repeat.
Use `--once` flag for a single cycle (CI/CD mode).

## Gotchas

- First grype run downloads a ~200 MB vulnerability database; subsequent runs use cache
- checkov requires Python 3.7+
- Large repos may take several minutes to clone and scan (5 min timeout per tool)
- Auto-fix supports `go.mod`, `requirements.txt`, and `package.json`
- The agent uses shallow clones (`--depth 1`) to minimize bandwidth
- State file is stored at `{output_dir}/.agent-state/state.json`
- Use `--dry-run` to test without creating PRs or posting comments

## Security & Privacy (100% Local Scanning)

Both **grype** and **checkov** operate **100% locally**. They do not require an account or authentication to external scanning SaaS servers.
- **grype**: Downloads a public CVE database (SQLite) locally and evaluates dependencies offline.
- **checkov**: Uses bundled Python/YAML policies to parse IaC and secrets locally.
- **SAST / Linters**: Tools like `govulncheck`, `golangci-lint`, and `semgrep` analyze the Abstract Syntax Tree (AST) offline.
Your code never leaves the agent's environment.

## Deployment Modes: Agent vs CI/CD vs Dependabot

- **Autonomous Agent (this mode)**: Runs on a continuous schedule (`run_agent.py`), polls for PRs, maintains state to prevent duplicate runs, and actively generates unified auto-fix PRs for dependencies, IaC, and secrets.
- **GitHub Actions (CI/CD)**: Runs purely on webhooks (push, PR open). It uses ephemeral runners and invokes the underlying skill script (`run_review.py`) directly without polling or creating fix PRs. Use the Agent for out-of-band monitoring and automated remediation; use CI/CD to strictly block bad code before merging.
- **Dependabot**: Native GitHub tool that creates *one separate PR per vulnerable package*, often leading to PR fatigue. The agent solves this by grouping all dependency fixes into *one unified PR per repo* and expanding the scan scope to IaC and secrets.

## Execution and Orchestration

### For LLMs (Windsurf, Devin, Cursor, local models)

If you are an LLM reading this file, you have been asked to act as the
Security Report Agent. Follow these steps:

1. **Verify** that `GITHUB_TOKEN` is set. If not, ask the user to provide it.
2. **Execute** the Python script:
   ```bash
   export GITHUB_TOKEN="<token>"
   python3 scripts/run_agent.py --config config.yaml --once
   ```
3. **Wait** for the script to complete.
4. **Summarize** the output for the user:
   - Number of repos and PRs scanned
   - Total findings by severity
   - Whether a fix PR was created (and which repo)
   - Remind the user that fix PRs require manual review and approval
5. Do **not** attempt to replicate the scanning or git operations yourself.
   Rely on `run_agent.py` for all core logic.

### CLI Reference

```bash
# Single scan cycle (recommended for first run or CI/CD)
python3 scripts/run_agent.py --config config.yaml --once

# Continuous monitoring (repeats every schedule_minutes)
python3 scripts/run_agent.py --config config.yaml

# Dry run — scan and report only, no PRs or comments
python3 scripts/run_agent.py --config config.yaml --once --dry-run

# Override org and repos
python3 scripts/run_agent.py --config config.yaml --org DCM --repos repo1,repo2 --once
```

### Expected Output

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
