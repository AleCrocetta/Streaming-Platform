#!/bin/sh
cd "$(dirname "$0")/.." || exit 1
if command -v python3 >/dev/null 2>&1; then
  python3 scripts/welcome.py
else
  printf 'Python 3.9+ not found. Install it with your distribution package manager.\n'
fi
