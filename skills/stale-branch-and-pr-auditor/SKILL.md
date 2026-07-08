---
name: stale-branch-and-pr-auditor
description: Scans GitHub Enterprise repositories for ALL open pull requests and ALL branches, classifies each by age severity (CRITICAL/HIGH/MEDIUM/LOW/RECENT/FRESH), presents clean summary tables, and interactively asks the user what to keep or remove. Supports single-repo, multi-repo, and org-wide scanning with human-in-the-loop guardrails. Use for repository hygiene and maintenance.
argument-hint: "[--org ORG] [--repo ORG/REPO] [--repos r1,r2] [--all-repos] [--stale-days N] [--dry-run] [--report-json PATH]"
---

# Stale Branch & PR Auditor

## When to use this skill

Use this skill to audit and clean up stale git branches or open pull requests across one or more repositories in a GitHub Enterprise instance (`https://eos2git.cec.lab.emc.com/`). Useful for:
- Periodic repository hygiene across an entire organization
- Identifying abandoned PRs and forgotten feature branches
- Reducing clutter for development teams

## Core Guardrails & Human-in-the-Loop Constraints

1.  **NO AUTOMATIC DELETION/CLOSING**: The tool will never close a PR or delete a branch without explicit, per-item interactive confirmation from the user.
2.  **SCAN EVERYTHING, ACT SELECTIVELY**: All open PRs and all non-default branches are scanned and displayed regardless of age. Only actions (close/delete) require user approval.
3.  **DRY-RUN MODE**: Use `--dry-run` to see the full audit report without any interactive prompts or destructive actions.
4.  **SEVERITY CLASSIFICATION**: Every item is classified by age into severity buckets (CRITICAL 2y+, HIGH 1y+, MEDIUM 6m+, LOW 3m+, RECENT 1m+, FRESH <1m) so teams can prioritize.

## Execution

```bash
# Single repo
python3 scripts/run.py --repo DCM/my-service

# Org-wide (all repos, report only)
python3 scripts/run.py --org DCM --all-repos --dry-run

# Multi-repo with custom threshold and JSON export
python3 scripts/run.py --org DCM --repos svc-a,svc-b --stale-days 90 --report-json audit.json
```

## Steps

### 1. Authentication & Scope Resolution
- Validates `GITHUB_TOKEN` is present.
- Resolves target repos from `--repo`, `--repos`, `--all-repos`, or interactive selection.

### 2. Scan ALL Open Pull Requests
- Fetches every open PR via paginated GitHub API calls (handles >100 PRs).
- Enriches each PR with: author, age in days, human-readable age, severity bucket, stale flag.
- Displays a sorted summary table (oldest first).
- Alerts the user about stale PRs exceeding the threshold.
- Interactively asks per-PR: **[k]eep / [c]lose / [b]oth (close + delete branch) / [s]kip**.

### 3. Scan ALL Branches
- Fetches every branch (excluding default) via paginated API calls.
- Resolves the latest commit date and author for each branch.
- Enriches each branch with: author, age, severity bucket, stale flag, last commit message.
- Displays a sorted summary table (oldest first).
- Alerts the user about stale branches.
- Interactively asks per-branch: **[d]elete / [k]eep / [s]kip**.

### 4. Summary & Report
- Per-repo summary with severity breakdown.
- Org-level summary when scanning multiple repos.
- Optional JSON export via `--report-json`.
