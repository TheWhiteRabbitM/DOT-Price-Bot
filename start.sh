#!/usr/bin/env bash
# DOT Price Bot — Linux / macOS launcher
# Make sure .env is configured before running.

set -e
cd "$(dirname "$0")"

# Load .env if present
if [ -f .env ]; then
  export $(grep -v '^#' .env | xargs)
fi

python3 bot.py
