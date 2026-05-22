"""
PDF Summarizer - Standalone Interactive Version
------------------------------------------------
Run directly to interactively summarize a PDF.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))
from summarize_pdf import generate_summary


def get_input(prompt_text):
    try:
        return input(prompt_text).strip()
    except KeyboardInterrupt:
        print("\n\n❌ Cancelled by user. Exiting...")
        exit(0)


def main():
    print("=" * 50)
    print("  📄  PDF SUMMARIZER  📄")
    print("=" * 50)

    file_path = get_input("\n1️⃣  Enter the path to your PDF file:\n> ")
    if not file_path:
        print("❌ No file path provided. Exiting.")
        return

    # Strip surrounding quotes if present
    file_path = file_path.strip("\"'")

    if not os.path.isfile(file_path):
        print(f"❌ File not found: {file_path}")
        return

    print("\n2️⃣  Choose summary format:")
    print("   [1] Brief (3-5 sentences)")
    print("   [2] Detailed (overview + topics + conclusions)")
    print("   [3] Bullet points")

    choice = get_input("\nEnter choice (1/2/3) [Default: 1]: ")
    format_map = {"1": "brief", "2": "detailed", "3": "bullets"}
    format_name = format_map.get(choice, "brief")

    print("\n⏳ Processing... (this may take a moment for large PDFs)\n")

    try:
        result = generate_summary(file_path, format_name)
        print("=" * 50)
        print("  ✅  SUMMARY READY  ✅")
        print("=" * 50 + "\n")
        if isinstance(result, dict):
            print(result.get("summary", str(result)))
        else:
            print(result)
        print("\n" + "=" * 50)
    except Exception as e:
        print(f"❌ Error: {e}")


if __name__ == "__main__":
    main()