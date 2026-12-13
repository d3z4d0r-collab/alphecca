#!/usr/bin/env bash
# dotore starten — Linux. Gleiches Verhalten wie Start.cmd auf Windows.
set -u
cd "$(dirname "$0")"
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8

PY=${PY:-}
if [ -z "$PY" ]; then
  for kandidat in python3.14 python3.13 python3; do
    command -v "$kandidat" >/dev/null 2>&1 && PY=$kandidat && break
  done
fi
if [ -z "$PY" ]; then
  echo "[FEHLER] Python 3.11+ nicht gefunden."
  exit 2
fi

if [ $# -eq 0 ]; then
  echo "[dotore] Telegram-Bridge startet. Token muss in DOTORE_TG_TOKEN stehen."
  exec "$PY" -m dotore.telegram
fi
exec "$PY" -m dotore "$@"
