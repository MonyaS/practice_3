#!/usr/bin/env bash
# Local runner: applies DB migrations, then starts the API.
# Reads .env from the project root. Stops it on Ctrl+C.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .env ]; then
    echo "$(date) - .env not found (cp .env.example .env)" >&2
    exit 1
fi
set -a; . ./.env; set +a

# Prefer the project venv (uv sync) when not already inside one
if [ -z "${VIRTUAL_ENV:-}" ] && [ -x .venv/bin/python ]; then
    PYTHON=.venv/bin/python
else
    PYTHON=${PYTHON:-python3}
fi

PIDS=()
cleanup() {
    echo "Stopping modules..."
    for PID in "${PIDS[@]}"; do kill "$PID" 2>/dev/null || true; done
    wait
}
trap cleanup SIGINT SIGTERM

(cd src &&  python -m alembic upgrade head )

echo "Starting app.py"
"$PYTHON" src/app.py & PIDS+=($!)

wait
