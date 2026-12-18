#!/bin/sh
# alphecca Dashboard im Browser — Linux/macOS. Ausfuehrbar machen: chmod +x dashboard.sh
cd "$(dirname "$0")" || exit 1
exec python3 -m alphecca serve --offen "$@"
