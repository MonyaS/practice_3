#!/bin/bash

source venv/bin/activate

if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
else
    echo "$(date) - .env file not found"
    exit 1
fi

PIDS=()

run_module() {
    echo "Running module: $@"
    python3 src/"$@" &
    PID=$!
    PIDS+=($PID)
}

cleanup() {
    echo "Stopping modules..."
    for PID in "${PIDS[@]}"; do
        kill "$PID"
    done
    exit
}

trap cleanup SIGINT SIGTERM

# Run modules (name without .py and with args if needed)
#alembic revision --autogenerate -m "add assistant_alias"
alembic upgrade head

wait
