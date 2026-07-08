# Workflow: review-scan

## Purpose

Run a comprehensive code review with full local security scanning **in a single command**. The workflow runner automatically checks/installs tools, clones the repository, runs grype (bd-scan) + checkov (prisma-scan), fetches GitHub API data, performs deep code analysis, and generates a unified report.

## Prerequisites

- Python 3.7+ installed
- `GITHUB_TOKEN` environment variable set (or pass `--token`)
- Internet connectivity for cloning and downloading tools

All other dependencies (grype, checkov, Python packages) are **auto-installed** by the workflow runner.

## Steps

### Step 1: Set GitHub Token

```bash
export GITHUB_TOKEN=<your-github-token>
```

### Step 2: Run the Workflow (Single Command)

Navigate to the skill directory and run the workflow runner:

```bash
cd agent-toolkit/skills/review-code-report
python3 scripts/run_workflow.py --org <org> --repo <repo-name>
```

This **single command** will:
1. ✅ Verify Python, git, GITHUB_TOKEN
2. ✅ Auto-install grype (bd-scan) if missing
3. ✅ Auto-install checkov (prisma-scan) if missing
4. ✅ Install Python dependencies if missing
5. ✅ Clone the repository (shallow clone `--depth 1`)
6. ✅ Run **grype** for dependency CVE scanning
7. ✅ Run **checkov** for IaC + secrets scanning
8. ✅ Fetch GitHub API data (files, PRs, commits, contributors)
9. ✅ Perform deep security analysis (file content pattern matching)
10. ✅ Generate comprehensive markdown + JSON reports
11. ✅ Clean up cloned repository
12. ✅ Display report summary with key metrics

**Multiple repositories:**

```bash
python3 scripts/run_workflow.py --org <org> --repos <repo1>,<repo2>,<repo3>
```

**Skip auto-install (if tools are already present):**

```bash
python3 scripts/run_workflow.py --org <org> --repo <repo-name> --no-auto-install
```

**Scan already-cloned local repo:**

```bash
python3 scripts/run_workflow.py --org <org> --repo <repo-name> --scan-path /path/to/local/repo
```

**Custom output directory:**

```bash
python3 scripts/run_workflow.py --org <org> --repo <repo-name> -o my-reports
```

**Pre-flight check only (no review):**

```bash
python3 scripts/run_workflow.py --org <org> --repo <repo-name> --preflight-only
```

### Step 3: Review Output

The workflow runner displays a summary at the end. To view full reports:

```bash
cat code-review-report/<org>-summary-report.md
cat code-review-report/<org>/<repo-name>/<date>/security-code-report.md
python3 -m json.tool code-review-report/<org>/<repo-name>/<date>/security-code-report.json | head -100
```

Key report sections:
- **Executive Summary** — Risk rating, security counts, quality grade
- **Security Analysis** — File content pattern findings (hardcoded secrets, injection, etc.)
- **Code Quality Metrics** — Detailed scoring breakdown with ✅/❌ per practice
- **Language Breakdown** — Bytes per language from GitHub API
- **Dependency Vulnerability Scan (grype)** — CVE table with fix versions
- **IaC & Secrets Scan (checkov)** — Check ID table with remediation
- **Dependencies** — Parsed from go.mod, requirements.txt, package.json, pom.xml
- **Pull Requests** — Open PRs with author, branch, labels
- **Recommendations** — Prioritized actions

### Step 4: Completion

> Full security review complete. Reports generated in `code-review-report/{org}/{repo}/{date}/`.
> Review Critical and High severity items first.

## End-to-End Example

### Input

User requests: "Run a full security scan review on connectivity-reporting-service in DCM org"

### Commands

```bash
export GITHUB_TOKEN=my_token
cd agent-toolkit/skills/review-code-report
python3 scripts/run_workflow.py --org DCM --repo connectivity-reporting-service
```

### Final Output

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
✓ Python dependencies OK (requests, urllib3)
✓ grype (bd-scan) — 0.82.0
✓ checkov (prisma-scan) — 3.2.200

Phase 2: Running Code Review + Security Scans
──────────────────────────────────────────────────
Analyzing repository: connectivity-reporting-service (REAL DATA)
  � Deep security analysis (file content + PR diffs)...
  📥 Cloning connectivity-reporting-service for local scanning...
  🔍 Running grype dependency vulnerability scan (bd-scan)...
  🔍 Running checkov IaC + secrets scan (prisma-scan)...
  ✓ Generated report for connectivity-reporting-service

Phase 3: Report Summary
──────────────────────────────────────────────────
✓ Summary report:  code-review-report/DCM-summary-report.md
✓ connectivity-reporting-service:
    Markdown: code-review-report/DCM/connectivity-reporting-service/2026-04-21/security-code-report.md
    Security: 0 Critical, 2 High, 5 Medium, 3 Low
    Quality:  B (80/100)
    grype:    12 dependency vulnerabilities
    checkov:  3 IaC/secrets findings

✓ Workflow complete
```
