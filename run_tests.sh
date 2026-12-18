#!/usr/bin/env bash
# alphecca: Tests ohne Netz, danach ein echter Doctor-Lauf gegen das Default-Backend.
set -u
cd "$(dirname "$0")"

PY=${PY:-python3}
echo "=== Tests ==="
$PY -m unittest discover -s alphecca/tests -t . -v 2>&1 | tail -5
TESTS=${PIPESTATUS[0]}

echo
echo "=== Doctor gegen das Default-Backend ==="
$PY -m alphecca.doctor --json 2>&1 | head -40

if [ "$TESTS" -ne 0 ]; then
  echo "TESTS ROT"
  exit 1
fi
echo "TESTS GRUEN"
