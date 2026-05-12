"""
Draft Email - Agent-Callable Script
------------------------------------
Generates an email draft using templates from the templates/ folder.

Usage:
    python draft_email.py --recipient "..." --message "..." --tone "..." --sender "..."
"""

import argparse
import os
import sys


def load_template(tone: str) -> str:
    """Load the appropriate template file based on tone."""
    # Resolve template path relative to this script
    script_dir = os.path.dirname(os.path.abspath(__file__))
    templates_dir = os.path.join(script_dir, "..", "templates")

    tone_normalized = tone.strip().lower()
    if tone_normalized == "casual":
        template_file = "casual.txt"
    else:
        template_file = "professional.txt"

    template_path = os.path.join(templates_dir, template_file)

    if not os.path.isfile(template_path):
        raise FileNotFoundError(f"Template not found: {template_path}")

    with open(template_path, "r", encoding="utf-8") as f:
        return f.read()


def draft_email(recipient: str, message: str, tone: str, sender: str) -> str:
    """Build the email by filling in the template."""
    template = load_template(tone)
    return (
        template
        .replace("{{RECIPIENT}}", recipient.strip())
        .replace("{{MESSAGE}}", message.strip())
        .replace("{{SENDER}}", sender.strip())
    )


def main():
    parser = argparse.ArgumentParser(description="Draft an email reply.")
    parser.add_argument("--recipient", required=True, help="Recipient's name")
    parser.add_argument("--message", required=True, help="Key message content")
    parser.add_argument("--tone", default="Professional", help="Professional or Casual")
    parser.add_argument("--sender", default="[Your Name]", help="Your name")

    args = parser.parse_args()

    try:
        output = draft_email(args.recipient, args.message, args.tone, args.sender)
        print(output)
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()