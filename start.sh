#!/bin/sh
# Standardgerichte prüfen: startet den lokalen Server und öffnet den Browser (macOS/Linux).
cd "$(dirname "$0")" || exit 1
export PYTHONUTF8=1
if command -v python3 >/dev/null 2>&1; then exec python3 server.py "$@"; fi
if command -v python >/dev/null 2>&1; then exec python server.py "$@"; fi
echo "Python wurde nicht gefunden. Bitte Python 3.9 oder neuer installieren: https://www.python.org/downloads/"
exit 1
