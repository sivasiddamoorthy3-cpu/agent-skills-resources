# Workflow: review-code

## Purpose

Run a GitHub API-based code review **without local scanning**. This mode fetches real data (files, PRs, commits, contributors), performs deep security pattern analysis on source files via the API, and generates detailed reports — no grype/checkov required.

Use this when you only need GitHub-level analysis without dependency or IaC scanning.

> **Prefer `review-scan` for full coverage.** This workflow skips grype and checkov scans.

## Prerequisites

- Python 3.7+ installed
- `GITHUB_TOKEN` environment variable set (or pass `--token`)

## Steps

### Step 1: Set GitHub Token

```bash
export GITHUB_TOKEN=<your-github-token>
```

### Step 2: Run the Review (Single Command)

```bash
cd agent-toolkit/skills/review-code-report
python3 scripts/run_review.py --org <org> --repo <repo-name> --no-verify-ssl
```

Or use the workflow runner (which will skip scans if tools are missing):

```bash
python3 scripts/run_workflow.py --org <org> --repo <repo-name> --no-auto-install
```

**Multiple repositories:**

```bash
python3 scripts/run_review.py --org <org> --repos <repo1>,<repo2>,<repo3> --no-verify-ssl
```

**Skip PR reviews:**

```bash
python3 scripts/run_review.py --org <org> --repo <repo-name> --no-prs --no-verify-ssl
```

### Step 3: View Reports

```bash
cat code-review-report/<org>-summary-report.md
cat code-review-report/<org>/<repo-name>/<date>/security-code-report.md
```

### Step 4: Completion

> Code review complete. For full security scanning, use `review-scan` workflow instead.

## End-to-End Example

```bash
export GITHUB_TOKEN=my_token
cd agent-toolkit/skills/review-code-report
python3 scripts/run_review.py --org DCM --repo connectivity-reporting-service --no-verify-ssl
cat code-review-report/DCM/connectivity-reporting-service/$(date +%Y-%m-%d)/security-code-report.md
```

Reports include: executive summary with risk rating, security analysis (file content patterns, PR diffs, commit analysis), code quality scoring breakdown, language breakdown, dependency parsing, pull requests, commits, contributors, and prioritized recommendations.
