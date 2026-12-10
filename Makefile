.PHONY: run up down logs ingest test evals

run:              ## docker compose up (rag+mcp+assistant) + CLI chat
	python3 main.py

up:                ## build + start the whole stack in the background
	docker compose up -d --build

down:              ## stop the whole stack
	docker compose down

logs:              ## follow every service's logs
	docker compose logs -f

ingest:            ## index evals/fixtures/corpus into rag's "policies" knowledge base
	cd rag && $(MAKE) ingest p=../evals/fixtures/corpus knowledge_base=policies

test:              ## unit tests for all three services (fast, no live infra)
	cd mcp && . .venv/bin/activate && python -m pytest tests -q
	cd assistant && pdm run pytest src/tests -q
	cd rag && uv run pytest -q test/

evals:             ## live-integration eval suite (needs `make up` + `make ingest` + a real LLM key)
	cd evals && ../assistant/.venv/bin/python run_tasks.py
