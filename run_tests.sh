#!/usr/bin/env bash
# Lokal CI: kör hela testsviten och en nyckelkontroll. Avslutar med fel om något fallerar.
set -euo pipefail
cd "$(dirname "$0")"
python3 -m pytest -q tests
if grep -rniE "api[_-]?key\s*=\s*['\"][A-Za-z0-9]{16,}" --include=*.py --include=*.md --include=*.json . --exclude-dir=.git; then
  echo "FEL: möjlig API-nyckel i koden"; exit 1
fi
echo "CI grönt"
