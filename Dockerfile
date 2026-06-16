FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# uv ставим из официального образа: зависимости устанавливаются строго по uv.lock,
# без повторного резолва. Это исключает попадание битых/yanked-версий в образ
# (например, сломанной tzlocal 5.4.2, которую тянул прежний pip install .).
COPY --from=ghcr.io/astral-sh/uv:0.11.17 /uv /uvx /bin/

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Манифесты и исходники нужны для установки проекта в виртуальное окружение
COPY pyproject.toml uv.lock README.md ./
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app

# --frozen: ставим ровно версии из uv.lock и не трогаем сам lock-файл.
# Dev-зависимости (pytest/ruff) не нужны в рантайме, поэтому не ставим extras.
RUN uv sync --frozen --no-cache

# Бинарники из .venv (uvicorn, celery, alembic) должны быть в PATH
ENV PATH="/app/.venv/bin:$PATH"

RUN adduser --disabled-password --gecos "" appuser
USER appuser

EXPOSE 8000
