#!/usr/bin/env bash
# Start or stop FinAlly. A thin wrapper around docker compose.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

case "${1:-}" in
  start)
    if [ ! -e .env ]; then
      cp .env.example .env
      echo "Created .env from .env.example. Add OPENROUTER_API_KEY to it to enable AI chat."
    fi
    # --wait returns once the container's health check (/api/health) passes
    if ! docker compose up -d --build --wait --wait-timeout 120; then
      echo "FinAlly did not start. See the logs with: docker compose logs" >&2
      exit 1
    fi
    echo "FinAlly is running at http://localhost:8000"
    ;;
  stop)
    docker compose down
    echo "FinAlly is stopped. Your data is kept."
    ;;
  *)
    echo "Usage: $0 start|stop" >&2
    exit 2
    ;;
esac
