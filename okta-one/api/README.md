# okta-one-api

Enterprise-grade [FastAPI](https://fastapi.tiangolo.com/) service — part of the `okta-one` monorepo.

## Stack

| Concern | Tool |
|---|---|
| Framework | FastAPI 0.115+ with async lifespan |
| Runtime | Python 3.12+, Uvicorn |
| Config | pydantic-settings v2 (env / .env file) |
| Logging | structlog (JSON in prod, colour console in dev) |
| Request tracing | asgi-correlation-id (`X-Request-ID`) |
| Package manager | [uv](https://docs.astral.sh/uv/) |
| Linter + formatter | Ruff |
| Type checker | mypy (strict) |
| Testing | pytest + pytest-asyncio + httpx |
| Containers | Docker (multi-stage) + docker compose |
| CI | GitHub Actions |

---

## Prerequisites

- [uv](https://docs.astral.sh/uv/getting-started/installation/) — `curl -LsSf https://astral.sh/uv/install.sh | sh`
- Python 3.12+ (uv manages this automatically)
- Docker (optional, for containerised local dev)

---

## Quick start

```bash
# 1. Enter the api directory
cd api

# 2. Install all dependencies (creates .venv and uv.lock)
make dev

# 3. Copy and configure environment variables
cp .env.example .env
# Edit .env — set DEBUG=true and LOG_JSON=false for local dev
# Generate TOKEN_SECRET with:
# uv run python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'

# 4. Run the development server with auto-reload
make start
```

The API is now available at <http://localhost:8000>.

`SESSION_SECRET` signs browser session cookies. `TOKEN_SECRET` encrypts stored
OAuth tokens and must be generated and stored independently; use the Fernet key
generation command above. Before deploying this change, rotate both secrets and
invalidate existing browser sessions and encrypted Redis credential records,
because values encrypted with the previous shared `SESSION_SECRET` cannot be
decrypted by `TOKEN_SECRET`.

Because `DEBUG=true`, the interactive docs are served at:

- Swagger UI — <http://localhost:8000/docs>
- ReDoc — <http://localhost:8000/redoc>
- OpenAPI JSON — <http://localhost:8000/openapi.json>

---

## Make targets

```
make help          # List all targets
make dev           # Install all deps (including dev)
make install       # Install production deps only
make lint          # Run ruff linter
make format        # Auto-fix + format with ruff
make typecheck     # Run mypy
make test          # Run the full test suite
make test-cov      # Tests + HTML/XML coverage report
make pre-commit    # Run all pre-commit hooks
make docker-build  # Build production Docker image
make docker-up     # Start via docker compose
make docker-down   # Stop docker compose services
make clean         # Remove build artefacts
```

---

## Running with Docker

```bash
# Build and start
make docker-up

# Tail logs
docker compose logs -f

# Stop
make docker-down
```

The service starts on port `8000` with `DEBUG=true` and `LOG_JSON=false` by default
(see `docker-compose.yml`).

---

## Testing

```bash
# Run all tests
make test

# Run with coverage
make test-cov

# Run a specific test file
uv run pytest tests/integration/api/v1/test_health.py -v

# Run only unit tests
uv run pytest tests/unit/ -v
```

Tests use `httpx.AsyncClient` with `ASGITransport` — no network socket required.

---

## Code quality

```bash
# Lint (check only)
make lint

# Lint + auto-fix + format
make format

# Type check
make typecheck

# Run all pre-commit hooks
make pre-commit
```

### Pre-commit hooks

Install the git hooks once per clone:

```bash
uv run pre-commit install
```

Hooks run automatically on `git commit`: ruff (lint + format) → mypy → file hygiene checks.

# Runing Post Sync webhook test