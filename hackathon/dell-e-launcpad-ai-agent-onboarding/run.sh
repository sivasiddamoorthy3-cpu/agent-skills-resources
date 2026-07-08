#!/usr/bin/env bash
# ────────────────────────────────────────────────────────────────
# LaunchPad AI Agent — Nexus VM Provisioning Runner
#
# Creates a Python venv, installs dependencies, and runs the script.
# Screenshots are saved to tmp/ and kept for debugging.
# To clean up:  rm -rf tmp/
# ────────────────────────────────────────────────────────────────
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/.venv"
TMP_DIR="${SCRIPT_DIR}/tmp"

# ── 0. System prerequisites ────────────────────────────────────
# Ensure sshpass is available (needed for SSH password auth)
if ! command -v sshpass &>/dev/null; then
    echo "  Installing sshpass …"
    sudo apt-get update -qq && sudo apt-get install -y -qq sshpass 2>/dev/null || true
fi

# Ensure python3-venv is available (required to create virtual envs)
if ! python3 -c "import ensurepip" 2>/dev/null; then
    echo "  python3-venv not found — installing …"
    sudo apt-get update -qq && sudo apt-get install -y -qq python3-venv 2>/dev/null || {
        echo "WARNING: Could not install python3-venv automatically."
        echo "         Run manually: sudo apt-get install python3-venv"
    }
fi

# ── 1. Create / repair virtual environment ─────────────────────
# If .venv exists but is broken (missing bin/activate), remove it
if [ -d "${VENV_DIR}" ] && [ ! -f "${VENV_DIR}/bin/activate" ]; then
    echo "  Broken .venv detected (missing bin/activate) — removing …"
    rm -rf "${VENV_DIR}"
fi

# Create venv if it doesn't exist
if [ ! -d "${VENV_DIR}" ]; then
    echo "  Creating Python virtual environment in ${VENV_DIR} …"
    if ! python3 -m venv "${VENV_DIR}"; then
        echo ""
        echo "ERROR: Failed to create virtual environment at ${VENV_DIR}"
        echo "Possible fixes:"
        echo "  - Install python3-venv: sudo apt-get install python3-venv"
        echo "  - Check Python is installed: python3 --version"
        echo "  - Ensure you have write permissions to ${SCRIPT_DIR}"
        exit 1
    fi
fi

# Final safety check
if [ ! -f "${VENV_DIR}/bin/activate" ]; then
    echo "ERROR: ${VENV_DIR}/bin/activate still missing after setup."
    echo "Try removing the venv and rerunning: rm -rf ${VENV_DIR} && ./run.sh"
    exit 1
fi

# ── 2. Activate venv ───────────────────────────────────────────
# shellcheck disable=SC1091
source "${VENV_DIR}/bin/activate"
echo "  Using Python: $(which python) ($(python --version))"

# ── 3. Install dependencies ────────────────────────────────────
echo "  Installing dependencies …"
pip install --quiet --upgrade pip
pip install --quiet -r "${SCRIPT_DIR}/requirements.txt"

# Install Playwright + browser if needed
if ! python -c "from playwright.async_api import async_playwright" 2>/dev/null; then
    echo "  Installing Playwright …"
    pip install --quiet playwright
fi
# Check for Chromium using a glob that works in conditionals
chromium_found=false
for d in "${HOME}/.cache/ms-playwright/chromium-"*/; do
    if [ -d "$d" ]; then
        chromium_found=true
        break
    fi
done
if [ "$chromium_found" = false ]; then
    echo "  Installing Chromium for Playwright …"
    python -m playwright install chromium
fi

# ── 4. Run the script ──────────────────────────────────────────
echo ""
python "${SCRIPT_DIR}/test_nexus_integration.py" "$@"
