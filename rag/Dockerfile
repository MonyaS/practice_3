# Образ застосунку. Збирається пайплайном Jenkins: docker build -f Dockerfile .
#
# Залежності ставляться тут же, з нуля, з публічних індексів (PyPI + CPU-збірка torch з
# download.pytorch.org) - ні токена, ні секретів, ні --build-arg не треба. Моделі
# BAAI/bge-m3 і BAAI/bge-reranker-v2-m3 в образ не вшиваються: вони завантажуються з
# Hugging Face при першому запиті/ingest і кешуються в HF_HOME (/hf_cache, змонтуйте том).
#
# Тести - частина збірки: стадія `test` ганяє ruff і pytest, а runtime копіює з неї маркер,
# тож червоні тести валять білд. Окремий етап Test у Jenkins не потрібен.
#
# Ролі контейнера (docker-entrypoint.sh) задаються через args у values-файлі:
#   api        HTTP API (порт 3010)
#   migrate    лише alembic upgrade head
# api накочує міграції на старті, якщо RUN_MIGRATIONS=1 (advisory lock у migrations/env.py
# серіалізує паралельні поди).
#
# Базові образи - публічні (docker.io, ghcr.io), без внутрішнього реєстру і без логіну.
# Жодних BuildKit-фіч (--mount, COPY --chmod): пайплайн збирає класичним білдером.
# ---------------------------------------------------------------------------
FROM ghcr.io/astral-sh/uv:latest AS uv

FROM python:3.11-slim-bookworm AS base

COPY --from=uv /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    HF_HOME=/hf_cache \
    PATH="/app/.venv/bin:$PATH"

# curl - ручна перевірка /ping усередині поду
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Маніфести окремим шаром: залежності кешуються незалежно від коду. Лише прод-залежності.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-default-groups

# Непривілейований користувач і кеш моделей Hugging Face (том успадковує власника).
RUN useradd --create-home --uid 1000 --shell /usr/sbin/nologin appuser \
    && mkdir -p /hf_cache \
    && chown -R appuser:appuser /hf_cache

COPY docker-entrypoint.sh ./
COPY src ./src

# chmod окремим кроком: класичний білдер не підтримує COPY --chmod, а права на
# хості/в git можуть бути 600 — тоді файли нечитабельні для appuser.
RUN chmod 755 docker-entrypoint.sh && chmod -R a+rX /app/src

# ---------------------------------------------------------------------------
# Тести: лінт і pytest на тих самих залежностях + група test. Без PostgreSQL і без
# завантаження моделей - вони в тестах замокані.
FROM base AS test
RUN uv sync --frozen --no-install-project --group test
COPY test ./test
RUN ruff check src test \
    && python -m pytest -q -p no:cacheprovider \
    && touch /tmp/.tests-passed

# ---------------------------------------------------------------------------
# Runtime: без групи test; маркер робить образ залежним від стадії test.
FROM base AS runtime
COPY --from=test /tmp/.tests-passed /tmp/.tests-passed

USER appuser

EXPOSE 3010

ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["api"]
