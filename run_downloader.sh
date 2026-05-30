#!/usr/bin/env bash
# Cross-platform launcher for Linux / macOS
set -e
cd "$(dirname "$0")"

# Create venv if missing
if [ ! -f ".venv/bin/python" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
    echo "Installing dependencies..."
    .venv/bin/pip install --upgrade pip --quiet
    .venv/bin/pip install -r requirements.txt --quiet
fi

# Ensure deps are up to date
.venv/bin/pip install -r requirements.txt --quiet 2>/dev/null || true

# Launch
.venv/bin/python youtube_downloader.py "$@"
