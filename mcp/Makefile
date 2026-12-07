.PHONY: help start test lint format clean install compile-deps

PYTHON := python
PIP := pip

help:
	@echo "Available commands:"
	@echo "  make install       - Install dependencies"
	@echo "  make start         - Start the MCP server"
	@echo "  make test          - Run all tests"
	@echo "  make lint          - Run linting checks"
	@echo "  make format        - Format code"
	@echo "  make compile-deps  - Compile requirements.txt from requirements.in"
	@echo "  make clean         - Clean cache and temp files"

install:
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt

compile-deps:
	$(PYTHON) -m pip install pip-tools
	pip-compile --strip-extras requirements.in

start:
	$(PYTHON) server.py

test:
	$(PYTHON) -m pytest tests/ -v

lint:
	$(PYTHON) -m flake8 . --max-line-length=88 --extend-ignore=E203,W503
	$(PYTHON) -m mypy . --ignore-missing-imports

format:
	$(PYTHON) -m black .
	$(PYTHON) -m isort .

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	rm -rf htmlcov/ .coverage 2>/dev/null || true
