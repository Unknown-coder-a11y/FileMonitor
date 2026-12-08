#!/usr/bin/env bash
# Builds a standalone executable for the OS you run this on (macOS / Linux).
set -e
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt pyinstaller
pyinstaller --onefile --name FileMonitor --console \
  --add-data "templates:templates" --add-data "static:static" \
  --collect-submodules watchdog --collect-submodules sqlalchemy.dialects.sqlite \
  main.py
echo "Done -> dist/FileMonitor"
