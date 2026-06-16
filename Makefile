.PHONY: dev test lint migrate down

dev:
	docker-compose up --build

test:
	uv run --extra dev pytest

lint:
	uv run --extra dev ruff check .

migrate:
	alembic upgrade head

down:
	docker-compose down
