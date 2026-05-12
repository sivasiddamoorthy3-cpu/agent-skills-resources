"""
Format Standup - Agent-Callable Script
---------------------------------------
This script accepts CLI arguments so AI agents can call it directly.

Usage:
    python format_standup.py --yesterday "..." --today "..." --blockers "..."
"""

import argparse
import sys


def format_standup(yesterday: str, today: str, blockers: str) -> str:
    """Build the formatted standup message."""
    if not blockers or blockers.strip().lower() in ["", "no", "none", "n/a"]:
        blockers = "None"

    return (
        f"Good morning team! ☀️\n\n"
        f"**Yesterday:**\n- {yesterday.strip()}\n\n"
        f"**Today:**\n- {today.strip()}\n\n"
        f"**Blockers:**\n- {blockers.strip()}"
    )


def main():
    parser = argparse.ArgumentParser(
        description="Format daily standup updates for Slack/Teams."
    )
    parser.add_argument("--yesterday", required=True, help="What you did yesterday")
    parser.add_argument("--today", required=True, help="What you're working on today")
    parser.add_argument("--blockers", required=False, default="None", help="Any blockers")

    args = parser.parse_args()

    try:
        output = format_standup(args.yesterday, args.today, args.blockers)
        print(output)
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()