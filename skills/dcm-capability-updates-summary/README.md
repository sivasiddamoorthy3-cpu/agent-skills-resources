# DCM Capability Updates Summary

A skill for monitoring the DCM workspace repository and tracking changes to capabilities, pull requests, branches, and Markdown files. Sends intelligent summaries to Microsoft Teams via webhook.

## Overview

This skill monitors the `DCM/dcm-workspace` repository on GitHub Enterprise and tracks:
- New pull requests created
- Pull requests merged
- Pull requests updated
- New branches created
- Changes to Markdown capability files with intelligent analysis
- Provides human-readable summaries of changes

## Features

- **Incremental Tracking**: Compares current state with previous run to identify new changes
- **Intelligent Markdown Analysis**: Reads and understands Markdown files to provide meaningful summaries
- **Teams Integration**: Sends formatted summaries to Microsoft Teams via webhook
- **State Persistence**: Maintains tracking state between runs with automatic backups
- **Dry Run Mode**: Test without sending to Teams
- **Configurable**: Supports custom repositories, timestamps, and state file locations
- **Rate Limit Handling**: Automatic retry with exponential backoff for API failures
- **API Call Limits**: Configurable limits to prevent excessive API usage and rate limit exhaustion
- **First Run Optimization**: Scans only recent history (configurable window) instead of entire repository
- **Comprehensive Logging**: Detailed logging for debugging and monitoring
- **Error Recovery**: Graceful handling of permission errors and API failures

## Installation

1. Ensure Python 3.8+ is installed
2. Install required dependencies:
```bash
pip install requests
```

3. Copy the example environment file:
```bash
cp config/.env.example config/.env
```

4. Edit `config/.env` with your configuration:
```bash
GITHUB_TOKEN=your_github_token_here
TEAMS_WEBHOOK_URL=https://outlook.office.com/webhook/your-webhook-url-here
```

## Usage

### Basic Usage

Run the skill with default settings:
```bash
python3 scripts/run.py
```

### Command Line Options

```bash
# Specify custom repository
python3 scripts/run.py --repo DCM/dcm-workspace

# Use custom timestamp (overrides state file)
python3 scripts/run.py --since "2026-06-30T00:00:00Z"

# Custom state file location
python3 scripts/run.py --state-file /path/to/state.json

# Custom environment file
python3 scripts/run.py --env-file /path/to/.env

# Dry run (print without sending to Teams)
python3 scripts/run.py --dry-run
```

### Environment Variables

Set these in `config/.env` or as environment variables:

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `GITHUB_TOKEN` | Yes | - | GitHub Enterprise API token with read access |
| `TEAMS_WEBHOOK_URL` | Yes | - | Microsoft Teams incoming webhook URL |
| `GITHUB_API_BASE` | No | `https://eos2git.cec.lab.emc.com` | GitHub Enterprise API base URL |
| `GITHUB_REPO` | No | `DCM/dcm-workspace` | Repository to monitor (format: ORG/REPO) |
| `STATE_FILE_PATH` | No | `./config/state.json` | Path to state file for tracking |
| `TIMEZONE` | No | `UTC` | Timezone for timestamp display |
| `FIRST_RUN_WINDOW_DAYS` | No | `7` | Days to scan on first run (no state file) |
| `MAX_PRS` | No | `100` | Maximum pull requests to fetch |
| `MAX_BRANCHES` | No | `50` | Maximum branches to fetch |
| `MAX_COMMITS` | No | `200` | Maximum commits to fetch |
| `MAX_MARKDOWN_FILES` | No | `50` | Maximum Markdown files to analyze |
| `API_RETRY_ATTEMPTS` | No | `3` | Number of retry attempts for failed API calls |
| `API_RETRY_DELAY` | No | `2` | Base delay between retry attempts (seconds) |
| `DISPLAY_LIMIT_PRS` | No | `50` | Maximum PRs to show in Teams notification |
| `DISPLAY_LIMIT_BRANCHES` | No | `50` | Maximum branches to show in Teams notification |
| `DISPLAY_LIMIT_MARKDOWN` | No | `100` | Maximum Markdown files to show in Teams notification |

## How It Works

### 1. Authentication & Configuration
- Loads GitHub token and Teams webhook URL from environment
- Initializes or loads state file for tracking

### 2. Change Detection
- Fetches pull requests, branches, and commits since last run
- Compares with tracked state to identify new/updated items

### 3. Markdown Analysis
- Identifies changed Markdown files
- Reads and parses Markdown content
- Analyzes structure (headings, sections, lists, code blocks)
- Compares old and new versions to generate intelligent summaries

### 4. Summary Generation
- Compiles all changes into a structured summary
- Categorizes by type (PRs, branches, Markdown files)
- Provides human-readable descriptions of changes

### 5. Teams Notification
- Formats summary as Teams message card
- Sends to configured webhook URL
- Handles errors with retries

### 6. State Update
- Saves current timestamp and tracking information
- Prepares for next incremental run

## Output Format

The Teams message includes:

- **Overview**: Statistics on detected changes
- **New Pull Requests**: List with titles, authors, and links
- **Merged Pull Requests**: List with merge information
- **Updated Pull Requests**: List of PRs with updates
- **New Branches**: List with commit details and authors
- **Markdown Changes**: Detailed analysis of file changes with intelligent summaries

## Example Teams Message

```
DCM Capability Updates Summary
Generated at 2026-06-30 11:00:00 UTC

New PRs: 3
Merged PRs: 2
Updated PRs: 5
New Branches: 1
Markdown Changes: 4

🆕 New Pull Requests (3)
• #123: Add new authentication capability by @john.doe
• #124: Update deployment pipeline by @jane.smith
• #125: Fix memory leak in service by @bob.wilson

✅ Merged Pull Requests (2)
• #120: Implement rate limiting by @alice.johnson
• #121: Add monitoring dashboard by @charlie.brown

📝 Markdown File Changes (4)
**capabilities/auth.md** (modified)
Title changed from 'Authentication' to 'Authentication v2'; Added 2 new heading(s): OAuth2, JWT; Modified 1 section(s): Configuration
```

## Performance & Rate Limiting

The skill includes several features to prevent rate limit exhaustion and optimize performance:

### API Call Limits
- **MAX_PRS**: Limits pull requests fetched (default: 100)
- **MAX_BRANCHES**: Limits branches fetched (default: 50)
- **MAX_COMMITS**: Limits commits fetched (default: 200)
- **MAX_MARKDOWN_FILES**: Limits Markdown files analyzed (default: 50)

### First Run Optimization
- **FIRST_RUN_WINDOW_DAYS**: On first run, only scans the last N days (default: 7)
- Prevents fetching entire repository history
- Reduces API calls significantly

### Automatic Retry
- **API_RETRY_ATTEMPTS**: Retries failed API calls (default: 3)
- **API_RETRY_DELAY**: Exponential backoff between retries (default: 2s)
- Handles rate limits gracefully with automatic waiting

### State File Backup
- Automatic backup of state file before updates
- Prevents data loss if update fails
- Backup stored as `state.json.backup`

### Logging
- Comprehensive logging for debugging
- Progress indicators for long-running operations
- Warning messages for skipped items

### Display Limits
- **DISPLAY_LIMIT_PRS**: Controls how many PRs appear in Teams message (default: 50)
- **DISPLAY_LIMIT_BRANCHES**: Controls how many branches appear in Teams message (default: 50)
- **DISPLAY_LIMIT_MARKDOWN**: Controls how many Markdown files appear in Teams message (default: 100)
- Separate from API fetch limits to allow fetching more than displaying
- Prevents overly long Teams messages while maintaining comprehensive tracking

## Scheduling

For regular monitoring, schedule the script using cron or your preferred scheduler:

```bash
# Run every hour
0 * * * * cd /path/to/skill && python3 scripts/run.py

# Run every day at 9 AM
0 9 * * * cd /path/to/skill && python3 scripts/run.py
```

## Troubleshooting

### No Changes Detected
- Check if the state file has a valid timestamp
- Verify GitHub token has proper permissions
- Ensure the repository has activity since the last run

### Teams Webhook Fails
- Verify the webhook URL is correct
- Check webhook is not disabled in Teams
- Ensure the message format is compatible

### GitHub API Errors
- Verify GitHub token is valid and not expired
- Check token has read access to the repository
- Ensure GitHub Enterprise API is accessible

### State File Issues
- Delete the state file to start fresh
- Check file permissions
- Ensure directory exists and is writable

## Development

### Project Structure

```
dcm-capability-updates-summary/
├── skill.yaml              # Skill metadata
├── SKILL.md               # Detailed skill documentation
├── README.md              # This file
├── config/
│   ├── .env.example       # Example environment variables
│   └── state.json         # State file (generated)
└── scripts/
    └── run.py             # Main execution script
```

### Adding Features

Key components to extend:
- `ChangeTracker`: Add new change types
- `MarkdownAnalyzer`: Enhance analysis logic
- `TeamsNotifier`: Customize message format
- `GitHubClient`: Add API methods

## License

This skill is part of the agent toolkit and follows the project's license.

## Support

For issues or questions, please refer to the main project documentation or contact the development team.
