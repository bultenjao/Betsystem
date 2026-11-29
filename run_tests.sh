#!/usr/bin/env bash
# Lokal CI: kör hela testsviten och en nyckelkontroll. Avslutar med fel om något fallerar.
set -euo pipefail
cd "$(dirname "$0")"
python3 -m pytest -q tests
# Nyckelkontroll: nyckel i tilldelning, i adress (apiKey=...), i JSON ("apiKey": "...") och i .env-form.
# tests/ undantas: där finns påhittade värden som just prövar att nycklar inte läcker.
MONSTER="(api[_-]?key|apikey|x-apisports-key|ntfy_topic|losenord|session_secret|authorization)[\"']?[[:space:]]*[=:][[:space:]]*[\"']?(bearer[[:space:]]+)?[A-Za-z0-9_-]{16,}"
if grep -rniE "$MONSTER" --include=*.py --include=*.md --include=*.json --include=*.yml --include=*.yaml --include=*.txt \
     --include=*.sh --include=*.html --include=*.env --include=*.toml . --exclude-dir=.git --exclude-dir=tests \
     --exclude-dir=__pycache__ --exclude=run_tests.sh; then
  echo "FEL: möjlig nyckel eller hemlighet i repot"; exit 1
fi
if git ls-files --error-unmatch .env >/dev/null 2>&1; then
  echo "FEL: .env är incheckad"; exit 1
fi
echo "CI grönt"
