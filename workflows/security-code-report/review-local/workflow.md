# Workflow: review-local

## Purpose

Scan an **already-cloned** local repository with grype (bd-scan) + checkov (prisma-scan) while also fetching GitHub API data. The local repo is never modified or deleted.

## Prerequisites

- Python 3.7+ installed
- `GITHUB_TOKEN` environment variable set
- Repository already cloned locally

## Steps

### Step 1: Set GitHub Token

```bash
export GITHUB_TOKEN=<your-github-token>
```

### Step 2: Run the Workflow (Single Command)

```bash
cd agent-toolkit/skills/review-code-report
python3 scripts/run_workflow.py --org <org> --repo <repo-name> --scan-path /path/to/local/repo
```

The workflow runner will auto-install grype/checkov if missing, then scan the local path. The local repository is **never modified or deleted**.

Or use the review script directly:

```bash
python3 scripts/run_review.py --org <org> --repo <repo-name> --scan-path /path/to/local/repo --no-verify-ssl
```

### Step 3: View Reports

```bash
cat code-review-report/<org>-summary-report.md
cat code-review-report/<org>/<repo-name>/<date>/security-code-report.md
```

### Step 4: Completion

> Local scan review complete. Local repository was NOT modified.

## End-to-End Example

```bash
export GITHUB_TOKEN=my_token
cd agent-toolkit/skills/review-code-report
python3 scripts/run_workflow.py --org DCM --repo connectivity-reporting-service \
  --scan-path /home/user/repos/connectivity-reporting-service
```

Reports include GitHub API data plus local grype CVE tables and checkov IaC/secrets findings.
