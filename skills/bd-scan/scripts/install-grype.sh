#!/bin/bash
# Auto-install script for grype
# Usage: bash install-grype.sh

set -e

echo "=== grype Auto-Installer ==="

# Check if grype is already installed
if which grype >/dev/null 2>&1; then
  echo "✓ grype is already installed: $(grype version 2>&1 | head -1)"
  exit 0
fi

echo "grype not found. Installing..."

# Detect OS
OS=$(uname -s | tr '[:upper:]' '[:lower:]')

if [[ "$OS" == "darwin" ]] && which brew >/dev/null 2>&1; then
  # macOS with Homebrew
  echo "Installing grype via Homebrew..."
  brew install grype
elif [[ "$OS" == "linux" ]]; then
  # Linux - download binary
  echo "Installing grype binary to /usr/local/bin..."
  if curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sudo sh -s -- -b /usr/local/bin; then
    echo "✓ Installed to /usr/local/bin"
  else
    # If /usr/local/bin install fails (permissions), try ~/.local/bin
    echo "Retrying install to ~/.local/bin..."
    mkdir -p ~/.local/bin
    curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b ~/.local/bin
    export PATH="$HOME/.local/bin:$PATH"
    
    # Add to bashrc if not already there
    if ! grep -q '.local/bin' ~/.bashrc 2>/dev/null; then
      echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
      echo "✓ Added ~/.local/bin to PATH in ~/.bashrc"
    fi
  fi
else
  echo "❌ Unsupported OS or Homebrew not found."
  echo ""
  echo "Please install grype manually:"
  echo "  macOS: brew install grype"
  echo "  Linux: curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin"
  echo "  Or download from: https://github.com/anchore/grype/releases"
  exit 1
fi

# Verify installation
if which grype >/dev/null 2>&1; then
  echo ""
  echo "✓ grype installed successfully!"
  echo "  Version: $(grype version 2>&1 | head -1)"
  echo ""
  echo "You can now use /bd-scan to scan for vulnerabilities."
else
  echo "❌ grype installation failed. Please install manually."
  exit 1
fi
