# External Customer Support Agent

AI-powered external support assistant agent with a modular architecture across API, LangGraph backend, MCP tools, frontend widget, and AWS/Terraform infrastructure.

This repository contains:
- User-facing widget (`frontend`)
- Runtime services (`api`, `backend`, `idgw`, `mcp`)
- Shared Python package (`common`)
- Infra-as-code (`infra`)
- Local development orchestration (`local`)
- Database migration assets (`db`)

## Project architecture at a glance

At a high level, user requests flow through the frontend widget into the API service, which delegates agent execution to the backend (LangGraph). 
The backend can call MCP tools (for example, knowledge retrieval) and returns grounded responses. 
Infrastructure in `infra` provides cloud runtime resources.

Primary flow:
1. User interacts with the chat widget (`frontend`).
2. Widget sends requests to the API layer (`api`).
3. API validates/authenticates requests and forwards to backend agent (`backend`).
4. Backend runs graph logic and may invoke MCP tools (`mcp`) for knowledge/tooling.
5. Response returns through API back to frontend.

## Repository structure

Key directories:

- `frontend/` — embeddable support chat widget and local hosting assets.
- `api/` — external API layer; separated for independent dependencies and scaling profile.
- `backend/` — LangGraph agent runtime and conversation flow logic.
- `idgw/` — Identity Gateway service; handles authorization, token exchange, and session cookie management.
- `mcp/` — MCP servers/tools, including knowledge search integration patterns.
- `common/` — shared Python package(s) used across services.
- `infra/` — OpenTofu stacks/modules for AWS resources and deployments.
- `db/` — database migration config and scripts.
- `local/` — Docker Compose-based local environment and helper env files.

## Core modules

### Frontend (`frontend/`)

The frontend builds an embeddable chat widget which will be integrated into external Okta support website.

### API (`api/`)

The API service is the entrypoint for chat requests.

Highlights:
- Designed as a separate service from backend to allow independent scaling
- Handles request ingress and integration with backend agent execution

### Identity Gateway (`idgw/`)

The Identity Gateway service handles authentication and session management for external users.

Highlights:
- Provides authorization, token exchange, and access token endpoints (`/api/idgw/authorize`, `/api/idgw/token`, `/api/idgw/exchange`)
- Manages signed cookies for secure session state
- Handles ref_id tokens and exchanging them for provider access tokens

### Backend (`backend/`)

The backend hosts the support agent logic and LangGraph graph implementation.

Highlights:
- Independent service/deployment from API
- Houses graph orchestration and agent execution behavior

### MCP (`mcp/`)

The MCP component exposes tools to the backend, including knowledge-search capabilities (for example, Bedrock KB-backed querying).

### Infrastructure (`infra/`)

Infrastructure is managed with OpenTofu and is organized by reusable modules, composable stacks, and per-environment roots.

### Local environment setup

Local development is orchestrated with Docker Compose from `local/`, bringing up API, backend, MCP, and related local components together.
To communicate with the agent started locally, you can use the CLI Client or the frontend widget (configured to point to local API).

To run the local environment, follow these steps:

#### 1. Create .env files

- `local/cli.env` - contains environment variables for the CLI Client.
At minimum, it should contain the following variable pointing to the API service endpoint, see `local/compose.yaml`:
```properties
AGENT_API_URL=http://localhost:8081
```

The following files are optional, you can create them if you want to customize environment for the API, Backend or MCP services:

- `local/api.env` - contains environment variables for the API.

- `local/backend.env` - contains environment variables for the Backend.

- `local/rag-mcp.env` - contains AWS credentials for the MCP server.

Note: all these .env files are in .gitignore, you need to create them manually.

#### 2. Connected vs. Disconnected mode

Each of the services API and Backend can be run in either Connected or Disconnected mode. 
Connected means a service runs locally but does use AWS services it would depend on if deployed to cloud.

Disconnected means a service runs locally and does not use any AWS services, instead it uses mocks or stub implementations.

By convention the disconnected mode is enabled if the environment variable ``AWS_REGION`` is set to ``local``.
Otherwise, the service is in connected mode and will attempt to connect to AWS services.

If a service (API or Backend) is in connected mode, you need to provide AWS credentials.
For your convenience, you can get credentials using AWS SSO (supposed to be set up during onboarding)
by running the following command from the root of the project:

```shell
make local-ada
```

Note: ADA stands for AWS Developer Authentication.

That command will run SSO login and export credentials in the correct format to `local/aws.env` which is already referenced by the compose config file.
After that you can run the services in connected mode (see next paragraph).

#### 3. Run locally

Go to the root of the project where the ``Makefile`` is located and run the following command to bring all the services up:
```shell
make local-up
```

To attach to the logs of all services, run:
```shell
make local-logs
```
To bring the services down, run:
```shell
make local-down
```

And to start CLI Client, run:
```shell
make local-cli
```

## Coding and testing convention

- This project uses namespace packages for Python services.
- Each directory is 1:1 to a deployable service or component, for example, `api/` is the API service, `backend/` is the Backend service, etc.
- Python components should use Python 3.13 or higher, in production Python runtime will be 3.13.
- Python code style is checked by `Ruff` linter. 
- Each Python-based component must have `src` and `tests` subdirectories.
- The common package prefix for all components is `okta.tdi.external`.
- Python test modules must be placed in the same namespace as the code they test, for example, tests for `okta.tdi.external.api.my_module.py` should be in `okta.tdi.external.api.my_module_test.py` in the `tests` directory.
- Pytest is used for testing Python code.
- Before creating a pull request run `make lint` and `make test`, the CI/CD will run those commands and block your PR if there are linting or testing errors.
- Note: for the very first time you need to run `make install` to install build-time dependencies, e.g. `Ruff`
