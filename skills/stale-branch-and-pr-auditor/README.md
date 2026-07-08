# Stale Branch & PR Auditor

A repository hygiene tool that scans GitHub Enterprise repositories for **all** open
pull requests and **all** branches, classifies each by age severity, and interactively
guides the user through keep/close/delete decisions — with human-in-the-loop guardrails
that prevent any accidental data loss.

---

## Why This Skill Exists

Modern engineering organizations operate dozens (or hundreds) of repositories across
multiple teams. Over time, two patterns silently erode developer productivity and
codebase health:

### The Long-Running Branch Problem

When feature branches live for weeks or months without being merged, they cause:

- **Merge-conflict accumulation** — the longer a branch diverges from `main`, the
  harder and riskier the eventual merge becomes. What started as a 20-line change
  can turn into a 500-line conflict resolution exercise.
- **Stale dependency drift** — libraries, APIs, and shared contracts evolve on
  `main`. Long-lived branches silently fall behind, introducing subtle runtime
  bugs that only surface after merge.
- **Knowledge silos** — the original author may have left the team or forgotten the
  context. Orphaned branches become a mystery nobody wants to touch.
- **CI/CD noise** — some teams run CI on all branches. Dozens of abandoned branches
  consume build minutes, queue slots, and cloud compute for code that will never ship.
- **Namespace pollution** — `git branch -r` becomes unusable when hundreds of dead
  branches clutter the output, making it hard to find the one branch that matters.

### The Long-Running PR Problem

Pull requests that stay open for extended periods signal deeper workflow issues:

- **Review fatigue** — a PR open for 6+ months is almost certainly not being reviewed.
  It becomes invisible in the backlog, wasting the effort that went into writing it.
- **Blocked deployments** — some branching strategies (e.g. GitFlow, release trains)
  gate releases on open PR counts. Stale PRs silently block the pipeline.
- **False metric inflation** — open PR counts feed into team health dashboards. 30
  open PRs look alarming, but if 25 are abandoned, the real number is 5.
- **Security exposure** — an old PR may reference outdated dependencies with known
  CVEs. If someone merges it months later without re-review, vulnerabilities enter
  the codebase.
- **Context loss** — PRs are discussions. When a PR goes cold for months, the review
  comments, design decisions, and linked issues lose their relevance.

### What This Skill Does About It

Instead of relying on developers to self-police, this skill provides an **automated,
org-wide hygiene sweep** that:

1. **Discovers everything** — scans all open PRs and all branches across one or many
   repos, using paginated API calls so nothing is missed.
2. **Loads Active Repos Only (DCM-specific)** — filters and loads only actively used
   repositories when target org is `DCM`, sourcing directly from the `repo-manifest.json`
   specification to omit archived or boilerplate repositories.
3. **Preflight Permission Audit** — checks whether you have `write/push` permissions
   for each repository. If read-only, it notifies you and prevents unusable interactive prompts.
4. **Classifies by urgency** — ages each item into severity buckets (CRITICAL, HIGH,
   MEDIUM, LOW, RECENT, FRESH) so teams know where to focus first.
5. **Cross-references PRs and branches** — warns you if a branch has an active PR
   before you delete it, and detects orphan branches with no associated PR.
6. **Keeps humans in control** — every destructive action requires explicit per-item
   confirmation on authorized repositories. Dry-run mode lets you audit without risk.
7. **Exports structured reports** — JSON output integrates with dashboards, Slack
   bots, or CI pipelines for recurring hygiene checks.

---

## Architecture

The skill follows a clean **three-layer architecture**: API Client, Audit Engine,
and Presentation + Interaction layer.

```mermaid
flowchart TB
    subgraph INPUT["Input Layer"]
        CLI["CLI Arguments\n--org, --repo, --repos\n--all-repos, --stale-days\n--dry-run, --report-json"]
        ENV["Environment\nGITHUB_TOKEN"]
    end

    subgraph CLIENT["GHE API Client"]
        direction TB
        AUTH["Token Auth\n+ Preflight Validation"]
        PAG["Auto-Pagination Engine\nFollows Link rel=next"]
        RATE["Rate-Limit Awareness\nX-RateLimit-Remaining"]
        RETRY["Retry with Backoff\nTransient failure recovery"]
        DCM_MANIFEST["DCM Manifest Loader\nParses repo-manifest.json"]
    end

    subgraph GHE["GitHub Enterprise API v3"]
        REPOS["/orgs/org/repos"]
        MANIFEST["/repos/DCM/dcm-workspace/contents/.../repo-manifest.json"]
        PRS["/repos/o/r/pulls"]
        BRANCHES["/repos/o/r/branches"]
        COMMITS["/repos/o/r/commits/sha"]
        ACTIONS["PATCH pulls - close\nDELETE refs - branch"]
    end

    subgraph ENGINE["Audit Engine - per repo"]
        direction TB
        PERM_SCAN["Push Permission Check\nGET /repos/o/r -> push permissions"]
        PR_SCAN["PR Scanner\nFetch all open PRs\nEnrich: age, severity\nlast activity, author"]
        BR_SCAN["Branch Scanner\nFetch all branches\nEnrich: age, severity\nauthor, commit msg"]
        XREF["Cross-Reference\nMap branches to PRs\nDetect orphan branches"]
    end

    subgraph PRESENTATION["Presentation Layer"]
        direction TB
        TABLES["Formatted Tables\nFixed-width columns\nSeverity icons\nSorted oldest-first"]
        SUMMARY["Summary Report\nPer-repo + org-level\nSeverity breakdown"]
    end

    subgraph INTERACTION["Interaction Layer - Human-in-the-Loop"]
        direction TB
        GATE_PERM["Permission Gate\nhas_push_access?"]
        NOTIFY["Stale Item Alerts\nCount + details"]
        GATE["Batch Gate\nReview one-by-one?"]
        PER_ITEM["Per-Item Prompts\nkeep / close / delete / both"]
        GUARD["Safety Guards\nDouble-confirm if\nbranch has active PR"]
    end

    subgraph OUTPUT_LAYER["Output Layer"]
        CONSOLE["Console Output\nTables + summaries"]
        JSON["JSON Report\n--report-json"]
        EXITCODE["Exit Code\n0 = clean, 1 = errors"]
    end

    CLI --> AUTH
    ENV --> AUTH
    AUTH --> PAG
    PAG --> RATE
    RATE --> RETRY

    RETRY --> REPOS
    RETRY --> MANIFEST
    RETRY --> PRS
    RETRY --> BRANCHES
    RETRY --> COMMITS

    REPOS --> ENGINE
    MANIFEST --> DCM_MANIFEST
    DCM_MANIFEST --> ENGINE
    PRS --> PR_SCAN
    BRANCHES --> BR_SCAN
    COMMITS --> BR_SCAN
    PERM_SCAN --> GATE_PERM
    PR_SCAN --> XREF
    BR_SCAN --> XREF

    XREF --> TABLES
    TABLES --> SUMMARY
    SUMMARY --> GATE_PERM
    GATE_PERM -->|Read-Only| CONSOLE
    GATE_PERM -->|Write Access| NOTIFY
    NOTIFY --> GATE
    GATE --> PER_ITEM
    PER_ITEM --> GUARD
    GUARD --> ACTIONS

    SUMMARY --> CONSOLE
    SUMMARY --> JSON
    SUMMARY --> EXITCODE
```

### Component Responsibilities

| Component | Role |
|---|---|
| **CLI / Input** | Parses arguments, resolves org/repo targets, validates environment |
| **GHE API Client** | Authenticated HTTP client with auto-pagination, rate-limit awareness, retry logic, and DCM `repo-manifest.json` resolution |
| **Audit Engine** | Per-repo scanner that fetches push access rights, open PRs, and branches, enriches with age/severity metadata, and cross-references branches to PRs |
| **Presentation** | Formats fixed-width tables sorted oldest-first with severity icons and per-repo + org-level summaries |
| **Interaction** | Human-in-the-loop action loop with push-permission checks, batch gating, per-item prompts, and safety guards for branches with active PRs |
| **Output** | Console display, optional JSON export, and meaningful exit codes |

---

## Standalone GHE Client vs. GitHub MCP Server

This skill embeds its own dedicated **GHE API Client** rather than relying on a external orchestration tool like the `github-eos2git` MCP server. Understanding the architectural differences helps clarify the scope and performance benefits of each.

### Detailed Comparison

| Feature / Metric | Standalone GHE API Client (Embedded in `run.py`) | `github-eos2git` MCP Server (Orchestrated by AI Agent) | Winner |
|---|---|---|---|
| **Architectural Purpose** | Built-in standalone engine for continuous, portable automated executions. | Orchestration layer used to expose repository tools to AI assistants in an IDE. | **GHE Client** (for standalone use) |
| **Execution Environment** | **100% Standalone.** Works on local terminals, remote servers, or CI/CD pipelines (Jenkins, GitHub Actions). | **Context-Locked.** Only works inside MCP-compliant AI environments or IDEs. | **GHE Client** (for portability) |
| **Performance** | **High Performance.** Executes paginated, batch, or multi-repo queries directly with minimal overhead. | **High Latency.** Demands complex model loops, tool-call serialization, and multiple LLM tokens per action. | **GHE Client** |
| **Automation** | **Fully Automated / Native.** Runs scheduled or script-driven checks inside pipelines out-of-the-box. | **Human-Triggered.** Requires an active conversation with an AI agent to issue commands. | **GHE Client** |
| **API Optimization** | Custom preflight, auto-pagination parsing, rate-limit throttle protection, and batch backoff retries. | Flat, generic endpoint tools. Deep loops (e.g. hundreds of PRs/branches) must be orchestrated by the agent. | **GHE Client** |
| **Human-in-the-Loop** | Lightning-fast terminal interface asking for user confirmation (`[k]eep/[c]lose`). | Prompts users in chat panels, waits for input, then schedules API tasks sequentially. | **GHE Client** |
| **Maintainability** | Simple, unified Python script utilizing core Python libraries (`sys`, `requests`, `argparse`). | Requires a running Node.js or Python MCP server runtime, environment files, and IDE configs. | **GHE Client** |
| **Convenience for AI** | Harder to write manually, but easier to execute repeatedly once built. | Very easy for an AI to quickly invoke during a conversation to explore or edit files. | **MCP Server** |

### Operational Recommendation

*   **Use the Embedded Standalone Client** when performing standard hygiene sweeps, running automated maintenance cron jobs, or executing audits inside CI/CD scripts. It is fast, self-contained, and works anywhere.
*   **Use the MCP Server** during development, manual workspace exploration, or context-heavy code review, where an AI developer is actively reviewing a PR and requires immediate repo state information.

---

---

## Execution Flow

```mermaid
sequenceDiagram
    participant U as User
    participant S as Skill (run.py)
    participant G as GitHub Enterprise API

    U->>S: python3 run.py --org DCM --all-repos
    S->>S: Validate GITHUB_TOKEN
    alt Org is DCM
        S->>G: GET /repos/DCM/dcm-workspace/.../repo-manifest.json
        G-->>S: Decoded JSON repos block (101 active repos)
    else Other Org
        S->>G: GET /orgs/ORG/repos (paginated)
        G-->>S: List of non-archived repos
    end

    loop For each resolved repo
        S->>G: GET /repos/ORG/repo (Check Permissions)
        G-->>S: Repo details (push permission true/false)
        S->>G: GET /repos/ORG/repo/pulls?state=open (paginated)
        G-->>S: All open PRs
        S->>S: Enrich PRs (age, severity, staleness)
        S->>G: GET /repos/ORG/repo/branches (paginated)
        G-->>S: All branches
        S->>G: GET /repos/ORG/repo/commits/{sha} (per branch)
        G-->>S: Commit details (date, author, message)
        S->>S: Enrich branches + cross-reference with PRs
        S->>U: Display PR table + branch table + summary
        alt User has Push Access
            S->>U: Alert stale items
            U->>S: Review one-by-one? [y/N]
            alt User says yes
                loop For each stale item
                    S->>U: Show item details + prompt action
                    U->>S: keep / close / delete / both
                    alt Destructive action
                        S->>G: PATCH /pulls (close) or DELETE /refs (branch)
                        G-->>S: Success/failure
                        S->>U: Confirm result
                    end
                end
            end
        else Read-Only Access
            S->>U: Inform read-only access (skip prompts)
        end
    end

    S->>U: Org-level summary (if multi-repo)
    S->>S: Export JSON report (if --report-json)
    S->>U: Audit complete
```

---

## Quick Start

```bash
export GITHUB_TOKEN="your-pat-token"

# Single repo — interactive mode
python3 scripts/run.py --repo DCM/connectivity-reporting-service

# Org-wide audit — dry-run (report only, no prompts)
python3 scripts/run.py --org DCM --all-repos --dry-run

# Multi-repo with custom threshold and JSON export
python3 scripts/run.py --org DCM --repos svc-a,svc-b --stale-days 90 --report-json audit.json

# Scan only stale items (skip fresh/recent)
python3 scripts/run.py --repo DCM/my-service --only-stale

# No args — will interactively ask for org and repo selection
python3 scripts/run.py
```

---

## Features

| Feature | Description |
|---|---|
| **Full Scan** | Scans ALL open PRs and ALL non-default branches — not just stale ones |
| **Severity Classification** | 6-tier age buckets: CRITICAL (2y+), HIGH (1y+), MEDIUM (6m+), LOW (3m+), RECENT (1m+), FRESH (<1m) |
| **Pagination** | Auto-follows GitHub `Link: rel="next"` headers — handles repos with 100+ PRs or branches |
| **Org-Wide Scan** | `--all-repos` scans every non-archived repo in an organization |
| **Multi-Repo** | `--repos svc-a,svc-b` scans a specific set of repos in one pass |
| **Interactive Selection** | No repo specified? Lists all org repos and lets you pick one, several, or all |
| **Human-in-the-Loop** | Every close/delete requires explicit per-item confirmation |
| **Branch-PR Cross-Reference** | Warns before deleting a branch that has an active open PR |
| **Rate-Limit Awareness** | Monitors `X-RateLimit-Remaining` and pauses before hitting GitHub API limits |
| **Retry with Backoff** | Transient HTTP failures are retried up to 3 times with exponential backoff |
| **Token Preflight Check** | Validates the `GITHUB_TOKEN` is valid before starting the scan |
| **Activity Tracking** | Tracks both PR creation date and last-updated date to distinguish abandoned vs active-but-old PRs |
| **Only-Stale Filter** | `--only-stale` shows only items exceeding the threshold, for focused cleanup sessions |
| **Dry-Run Mode** | `--dry-run` shows tables and summaries without any interactive prompts |
| **JSON Report** | `--report-json audit.json` exports structured audit data for CI or dashboards |
| **Org Summary** | Aggregate org-level summary when scanning multiple repos |
| **Exit Codes** | Returns `0` on clean run, `1` if errors occurred during scanning |

---

## Severity Guide

| Icon | Severity | Age Threshold | Recommended Action |
|---|---|---|---|
| 🔴 | CRITICAL | 2+ years | Almost certainly dead. Close/delete unless explicitly maintained. |
| 🟠 | HIGH | 1–2 years | Very likely abandoned. Reach out to author before removing. |
| 🟡 | MEDIUM | 6–12 months | Probably stale. Review with team lead. |
| 🔵 | LOW | 3–6 months | Getting old. Flag for next sprint cleanup. |
| 🟢 | RECENT | 1–3 months | Normal for active development. Monitor. |
| ✅ | FRESH | < 1 month | Healthy. No action needed. |

---

## CLI Reference

| Argument | Default | Description |
|---|---|---|
| `--org` | — | GitHub Enterprise organization name |
| `--repo` | — | Single repo (`ORG/REPO` or just `REPO` if `--org` is set) |
| `--repos` | — | Comma-separated repo names (requires `--org`) |
| `--all-repos` | off | Scan all non-archived repos in the org |
| `--stale-days` | 180 | Days after which a PR/branch is flagged stale |
| `--only-stale` | off | Show only items exceeding the stale threshold |
| `--dry-run` | off | Report only — no interactive prompts |
| `--report-json` | — | Path to export the JSON audit report |
| `--url` | `https://eos2git.cec.lab.emc.com` | GitHub Enterprise base URL |

---

## Guardrails & Safety

- **No automatic actions** — the tool never closes a PR or deletes a branch without
  explicit per-item user confirmation.
- **Default branch protected** — the repo's default branch (e.g. `main`, `master`)
  is always excluded from the branch scan.
- **Branch-PR safety** — if a branch has an associated open PR, the tool warns the
  user and requires a double-confirmation before deletion.
- **Batch gating** — before walking through items one-by-one, the tool asks
  "Review one-by-one?" so users can skip the interactive loop entirely.
- **Dry-run safe** — use `--dry-run` for read-only audits in CI pipelines or shared
  environments. No prompts, no mutations, just data.
- **Rate-limit safe** — monitors GitHub API rate limits and pauses automatically
  to avoid exceeding thresholds during large org-wide scans.
- **Retry resilience** — transient network or API errors are retried with exponential
  backoff instead of crashing mid-scan.

---

## Prerequisites

- **Python 3.8+**
- **`requests`** library (`pip install requests`)
- **`GITHUB_TOKEN`** — a GitHub Enterprise Personal Access Token with `repo` scope
- Network access to `https://eos2git.cec.lab.emc.com` (or your GHE instance)
