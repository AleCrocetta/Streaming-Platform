#!/bin/sh
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then
  python3 updater.py
else
  printf 'Python 3.9+ not found. Install it from https://www.python.org/downloads/\n'
  printf 'Press ENTER to exit...'
  read -r _
fi
