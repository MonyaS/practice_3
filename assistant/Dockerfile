FROM python:3.11-slim

WORKDIR /app

ENV PYTHONPATH=/app/src
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Mirrors [project.dependencies] in pyproject.toml (no build-system there: `pdm.distribution = false`,
# this app is never packaged/published, so a plain pip install list is simpler than a wheel build).
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir \
    "fastapi>=0.115" "uvicorn>=0.30" "pydantic>=2" "jinja2>=3.1" "python-multipart>=0.0.9" \
    "redis>=5.0" "prometheus-client>=0.20" \
    "requests>=2.31" "python-dotenv>=1.0" \
    "langchain>=1.3.13" "langchain-core" "langchain-openai" "langchain-google-genai>=2.1.12" \
    "langchain-mcp-adapters" \
    "mcp>=1.27,<2.0" "sqlalchemy>=1.4.0,<2.0" "pymysql>=1.2.0" "alembic>=1.18.4" \
    "aiomysql>=0.3.2" "aiofiles>=25.1.0"

COPY src ./src

RUN useradd --create-home --shell /bin/bash app && chown -R app:app /app
USER app

EXPOSE 3009
CMD ["python", "src/app.py"]
