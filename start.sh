#!/usr/bin/env bash
set -euo pipefail
PORT="${1:-8787}"
echo "Starting RelayVault on http://127.0.0.1:${PORT} ..."
exec python3 "$(dirname "$0")/server.py" --port "$PORT"
