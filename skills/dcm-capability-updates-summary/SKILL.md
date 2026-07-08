---
name: dcm-capability-updates-summary
description: Monitors the DCM workspace repository for changes since the last run, tracks new PRs, branches, and merges, analyzes Markdown file changes intelligently, and sends a detailed human-readable summary to a Teams webhook. Use to stay informed about capability updates in the DCM workspace.
argument-hint: "[--repo ORG/REPO] [--since TIMESTAMP] [--state-file PATH] [--dry-run]"
---

# DCM Capability Updates Summary

## When to use this skill

Use this skill to monitor and track changes in the DCM workspace repository (`https://eos2git.cec.lab.emc.com/DCM/dcm-workspace`). Useful for:
- Staying informed about new capabilities being added or updated
- Tracking new pull requests and branches
- Understanding changes to Markdown capability files
- Receiving automated summaries via Microsoft Teams
- Comparing changes between runs to identify what's new

## Core Features

1. **Change Tracking**: Compares the current state with the previous run to identify what's new
2. **PR Monitoring**: Tracks new PRs created, PRs merged, and PR updates
3. **Branch Monitoring**: Tracks new branches created and branch updates
4. **Markdown Analysis**: Intelligently reads and summarizes changes to Markdown files
5. **Teams Integration**: Sends detailed human-readable summaries to a configured Teams webhook
6. **State Persistence**: Maintains state between runs to enable incremental tracking

## Prerequisites

- GitHub Enterprise token with read access to `DCM/dcm-workspace` repository
- Teams webhook URL configured in environment variables
- Python 3.8+ with required dependencies

## Execution

```bash
# Default run (tracks state from previous run)
python3 scripts/run.py

# Specify custom state file location
python3 scripts/run.py --state-file /path/to/state.json

# Dry run (print summary without sending to Teams)
python3 scripts/run.py --dry-run

# Custom repository (default: DCM/dcm-workspace)
python3 scripts/run.py --repo DCM/dcm-workspace

# Custom since timestamp (overrides state file)
python3 scripts/run.py --since "2026-06-30T00:00:00Z"
```

## Steps

### 1. Authentication & Configuration
- Validates `GITHUB_TOKEN` is present for GitHub Enterprise API access
- Loads Teams webhook URL from `TEAMS_WEBHOOK_URL` environment variable
- Loads or initializes state file to track previous run information

### 2. Fetch Repository Activity
- Fetches all pull requests created, updated, or merged since the last run
- Fetches all branches created or updated since the last run
- Collects metadata for each item (author, timestamp, title, description)

### 3. Analyze Markdown File Changes
- Identifies changed Markdown files in commits since the last run
- Reads and parses Markdown content to understand changes
- Uses intelligent analysis to summarize what changed in human-readable terms
- Categorizes changes by type (new capability, update, deletion, etc.)

### 4. Generate Summary
- Compiles a comprehensive summary including:
  - New PRs with titles, authors, and descriptions
  - Merged PRs with merge information
  - Updated PRs with what changed
  - New branches with purpose and author
  - Detailed Markdown file changes with intelligent summaries
  - Statistics on number of changes

### 5. Send to Teams
- Formats the summary in a clean, human-readable Teams message format
- Sends the formatted summary to the configured Teams webhook
- Handles webhook errors gracefully with retries

### 6. Update State
- Updates the state file with the current run timestamp
- Persists tracking information for the next run
- Ensures incremental tracking between executions

## Environment Variables

Create a `.env` file in the `config/` directory or set these environment variables:

```bash
# Required: GitHub Enterprise token for API access
GITHUB_TOKEN=your_github_token_here

# Required: Teams webhook URL for sending summaries
TEAMS_WEBHOOK_URL=https://outlook.office.com/webhook/your-webhook-url

# Optional: Custom state file path (default: ./config/state.json)
STATE_FILE_PATH=./config/state.json

# Optional: GitHub Enterprise API base URL (default: https://eos2git.cec.lab.emc.com)
GITHUB_API_BASE=https://eos2git.cec.lab.emc.com
```

## Output Format

The Teams summary includes:

- **Overview**: Quick stats on changes (X new PRs, Y merged PRs, Z branches, etc.)
- **New Pull Requests**: List of newly created PRs with details
- **Merged Pull Requests**: List of recently merged PRs
- **Updated Pull Requests**: PRs that were updated since last run
- **New Branches**: List of new branches with author info
- **Markdown Changes**: Detailed analysis of changes to Markdown capability files
- **Change Summary**: Human-readable description of what changed in each file

## Error Handling

- Missing GitHub token: Exits with clear error message
- Missing Teams webhook: Exits with clear error message
- API failures: Logs error and continues with available data
- Webhook failures: Logs error and retries up to 3 times
- State file corruption: Recovers by initializing new state
