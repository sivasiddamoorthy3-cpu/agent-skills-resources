#!/bin/bash
# Auto-install script for checkov
# Usage: bash install-checkov.sh

set -e

echo "=== checkov Auto-Installer ==="

# Check if checkov is already installed
if which checkov >/dev/null 2>&1; then
  echo "✓ checkov is already installed: $(checkov --version 2>&1 | head -1)"
  exit 0
fi

echo "checkov not found. Installing..."

# Check for Python 3
if ! which python3 >/dev/null 2>&1; then
  echo "❌ Python 3 is required but not found."
  echo ""
  echo "Please install Python 3.7+ first:"
  echo "  macOS: brew install python3"
  echo "  Ubuntu/Debian: sudo apt install python3 python3-pip"
  echo "  RHEL/CentOS: sudo yum install python3 python3-pip"
  exit 1
fi

echo "✓ Python 3 found: $(python3 --version)"

# Try pipx first (isolated install, preferred)
if which pipx >/dev/null 2>&1; then
  echo "Installing checkov via pipx (isolated environment)..."
  pipx install checkov
# Try pip3
elif which pip3 >/dev/null 2>&1; then
  echo "Installing checkov via pip3..."
  pip3 install --user checkov
  
  # Add user bin to PATH if not already there
  export PATH="$HOME/.local/bin:$PATH"
  if ! grep -q '.local/bin' ~/.bashrc 2>/dev/null; then
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
    echo "✓ Added ~/.local/bin to PATH in ~/.bashrc"
  fi
# Try pip
elif which pip >/dev/null 2>&1; then
  echo "Installing checkov via pip..."
  pip install --user checkov
  
  export PATH="$HOME/.local/bin:$PATH"
  if ! grep -q '.local/bin' ~/.bashrc 2>/dev/null; then
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
    echo "✓ Added ~/.local/bin to PATH in ~/.bashrc"
  fi
else
  echo "❌ pip/pip3 not found."
  echo ""
  echo "Please install pip first:"
  echo "  macOS: brew install python3"
  echo "  Ubuntu/Debian: sudo apt install python3-pip"
  echo "  RHEL/CentOS: sudo yum install python3-pip"
  exit 1
fi

# Verify installation
if which checkov >/dev/null 2>&1; then
  echo ""
  echo "✓ checkov installed successfully!"
  echo "  Version: $(checkov --version 2>&1 | head -1)"
  echo ""
  echo "You can now use /prisma-scan to scan for vulnerabilities."
else
  echo "❌ checkov installation failed. Please install manually."
  echo ""
  echo "Try:"
  echo "  pip install pipx"
  echo "  pipx install checkov"
  exit 1
fi
