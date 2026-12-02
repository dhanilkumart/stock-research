# dastock — convenience targets
# Most commands are added in later sessions as features land.

.PHONY: help install lint test

help:
	@echo "Available targets:"
	@echo "  install   - Install dependencies via uv"
	@echo "  lint      - Run ruff + mypy"
	@echo "  test      - Run pytest"

install:
	uv sync --extra dev

lint:
	uv run --extra dev ruff check src tests
	uv run --extra dev mypy src

test:
	uv run --extra dev pytest

.PHONY: db-up dev build
db-up:
	docker compose up -d --wait

dev:
	cd frontend && bun run dev

build:
	cd frontend && bun run build
