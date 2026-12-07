#!/bin/bash
# Startup script for the MCP server

set -e

if [ ! -f ".env" ]; then
    echo ".env file not found. Create it from the template: cp .env.example .env"
    exit 1
fi

python server.py
