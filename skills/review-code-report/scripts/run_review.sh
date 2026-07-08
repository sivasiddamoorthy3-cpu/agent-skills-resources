#!/bin/bash
#
# run_review.sh - Wrapper script for running the review-code-report skill
#
# Usage:
#   ./run_review.sh --org DCM
#   ./run_review.sh --org DCM --repos repo1,repo2
#   ./run_review.sh --org DCM --help

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_SCRIPT="$SCRIPT_DIR/run_review.py"

# Check if Python is available
if ! command -v python3 &> /dev/null; then
    echo "Error: Python 3 is required but not installed."
    exit 1
fi

# Check if the Python script exists
if [ ! -f "$PYTHON_SCRIPT" ]; then
    echo "Error: run_review.py not found at $PYTHON_SCRIPT"
    exit 1
fi

# Run the Python script with all arguments
python3 "$PYTHON_SCRIPT" "$@"
