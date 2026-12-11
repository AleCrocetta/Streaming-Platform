#!/bin/sh
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then
  python3 "$(pwd)/scripts/welcome.py"
else
  printf "Python 3.9 or newer is needed. Download from https://www.python.org/downloads/\n"
  printf "Press Enter to close..."
  read -r _
fi
