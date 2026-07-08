# Workflow: install-scan-tools

## Purpose

Install all prerequisite tools required for the review-code-report skill with integrated security scanning (grype for bd-scan, checkov for prisma-scan).

> **Note:** The `run_workflow.py` script **auto-installs** missing tools. You only need this workflow if you want to install tools manually or verify your setup.

## Automatic Installation (Recommended)

The workflow runner handles all setup automatically:

```bash
cd agent-toolkit/skills/review-code-report
python3 scripts/run_workflow.py --org <org> --repo <repo> --preflight-only
```

This checks and auto-installs: Python deps, grype, checkov, and validates GITHUB_TOKEN.

## Manual Installation

### Step 1: Python Dependencies

```bash
pip3 install -r agent-toolkit/skills/review-code-report/scripts/requirements.txt
```

### Step 2: grype (bd-scan)

```bash
curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin
grype version
```

### Step 3: checkov (prisma-scan)

```bash
pip install checkov
checkov --version
```

### Step 4: GitHub Token

```bash
export GITHUB_TOKEN=<your-github-token>
```

### Step 5: Verify All Tools

```bash
echo "Python:  $(python3 --version 2>&1)" && \
echo "grype:   $(grype version 2>&1 | head -1)" && \
echo "checkov: $(checkov --version 2>&1)" && \
echo "Token:   ${GITHUB_TOKEN:+SET}"
```

## Completion

> All tools installed. Run `python3 scripts/run_workflow.py --org <org> --repo <repo>` to start.
