"""
Email Reply Drafter - Standalone Interactive Version
-----------------------------------------------------
Run directly to interactively draft professional or casual email replies.

Usage:
    python email_drafter.py
"""

import os
import sys

# Add scripts directory to path so we can import draft_email
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))
from draft_email import draft_email


def get_input(prompt_text):
    """Get user input with graceful Ctrl+C handling."""
    try:
        return input(prompt_text).strip()
    except KeyboardInterrupt:
        print("\n\n❌ Cancelled by user. Exiting...")
        sys.exit(0)


def main():
    print("=" * 50)
    print("  📧  EMAIL REPLY DRAFTER  📧")
    print("=" * 50)

    # Step 1: Recipient
    recipient = get_input("\n1️⃣  Recipient's name:\n> ")
    if not recipient:
        print("❌ Recipient name is required. Exiting.")
        return

    # Step 2: Key message
    message = get_input("\n2️⃣  Key message / main points:\n> ")
    if not message:
        print("❌ Message content is required. Exiting.")
        return

    # Step 3: Tone
    print("\n3️⃣  Choose tone:")
    print("   [1] Professional (default)")
    print("   [2] Casual")
    choice = get_input("\nEnter choice (1/2) [Default: 1]: ")
    tone = "Casual" if choice == "2" else "Professional"

    # Step 4: Sender
    sender = get_input("\n4️⃣  Your name [Default: Your Name]:\n> ")
    if not sender:
        sender = "Your Name"

    # Generate email
    print(f"\n⏳ Drafting {tone.lower()} email...\n")

    try:
        output = draft_email(recipient, message, tone, sender)
        print("=" * 50)
        print("  ✅  EMAIL DRAFTED  ✅")
        print("=" * 50 + "\n")
        print(output)
        print("\n" + "=" * 50)
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
