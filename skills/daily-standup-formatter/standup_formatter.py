"""
Daily Standup Formatter - Standalone Interactive Version
---------------------------------------------------------
Run directly to interactively format daily standup updates
into Slack/Teams-ready messages.

Usage:
    python standup_formatter.py
"""

import os
import sys

# Add scripts directory to path so we can import format_standup
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))
from format_standup import format_standup


def get_input(prompt_text):
    """Get user input with graceful Ctrl+C handling."""
    try:
        return input(prompt_text).strip()
    except KeyboardInterrupt:
        print("\n\n❌ Cancelled by user. Exiting...")
        sys.exit(0)


def main():
    print("=" * 50)
    print("  📣  DAILY STANDUP FORMATTER  📣")
    print("=" * 50)

    # Step 1: Yesterday
    yesterday = get_input("\n1️⃣  What did you do yesterday?\n> ")
    if not yesterday:
        print("❌ Yesterday's update is required. Exiting.")
        return

    # Step 2: Today
    today = get_input("\n2️⃣  What are you working on today?\n> ")
    if not today:
        print("❌ Today's plan is required. Exiting.")
        return

    # Step 3: Blockers
    blockers = get_input("\n3️⃣  Any blockers? (press Enter for 'None'):\n> ")
    if not blockers:
        blockers = "None"

    # Generate formatted standup
    print("\n⏳ Formatting your standup...\n")

    try:
        output = format_standup(yesterday, today, blockers)
        print("=" * 50)
        print("  ✅  STANDUP READY — Copy & Paste!  ✅")
        print("=" * 50 + "\n")
        print(output)
        print("\n" + "=" * 50)
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
