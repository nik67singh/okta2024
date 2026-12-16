.DEFAULT_GOAL := help
SHELL         := /bin/bash

UV          := uv
PYTEST      := $(UV) run pytest
RUFF        := $(UV) run ruff
MYPY        := $(UV) run mypy
PRE_COMMIT  := $(UV) run pre-commit

.PHONY: help install dev start lint format typecheck test test-cov \
        docker-build docker-up docker-down pre-commit clean

help: ## Show available make targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------------------
# Dependency management
# ---------------------------------------------------------------------------
install: ## Install production dependencies only
	$(UV) sync --no-group dev

dev: ## Install all dependencies (including dev)
	$(UV) sync

start: ## Start the development server with auto-reload
	$(UV) run uvicorn app.main:app --reload --reload-exclude .venv --host 0.0.0.0 --port 8000

# ---------------------------------------------------------------------------
# Code quality
# ---------------------------------------------------------------------------
lint: ## Run ruff linter (check only, no fixes)
	$(RUFF) check src/ tests/

format: ## Auto-fix lint issues and format code with ruff
	$(RUFF) format src/ tests/
	$(RUFF) check --fix src/ tests/

typecheck: ## Run mypy static type checker
	$(MYPY) src/

pre-commit: ## Run all pre-commit hooks against every file
	$(PRE_COMMIT) run --all-files

# ---------------------------------------------------------------------------
# Testing
# ---------------------------------------------------------------------------
test: ## Run the full test suite
	$(PYTEST)

test-cov: ## Run tests and generate an HTML + XML coverage report
	$(PYTEST) --cov=app --cov-report=html --cov-report=xml --cov-report=term-missing

# ---------------------------------------------------------------------------
# Docker
# ---------------------------------------------------------------------------
docker-build: ## Build the production Docker image
	docker build -t okta-one-api .

docker-up: ## Start services via docker compose (rebuilds if needed)
	docker compose up --build -d

docker-down: ## Stop and remove docker compose services
	docker compose down

# ---------------------------------------------------------------------------
# Housekeeping
# ---------------------------------------------------------------------------
clean: ## Remove all build artefacts and caches
	rm -rf .venv dist .mypy_cache .pytest_cache .ruff_cache htmlcov .coverage coverage.xml
	find . -type d -name __pycache__ -exec rm -rf {} +
