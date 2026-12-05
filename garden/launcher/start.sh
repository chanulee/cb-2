#!/usr/bin/env bash
# What the desktop icon runs. A thin wrapper around `bloom` (garden/bin/bloom), which does the
# same from a terminal or over SSH, with or without a desktop.
#   start.sh               turn Bloom on and open the dashboard
#   start.sh --background  turn Bloom on without opening a browser
#   start.sh --stop        turn Bloom off (frees the LLM's memory)
set -euo pipefail

BLOOM="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/bin/bloom"
case "${1:-}" in
    --stop) exec "$BLOOM" off ;;
    --background) exec "$BLOOM" on ;;
    *) "$BLOOM" on & sleep 2; exec "$BLOOM" open ;;
esac
