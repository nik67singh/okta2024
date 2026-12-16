.PHONY: ci install-build \
lint-common lint-api lint-backend lint-idgw lint-mcp lint \
test-common test-api test-backend test-idgw test-mcp test \
local-ada local-cli local-up local-logs local-down local-plan \
utterances-synth utterances-ingest

# -----------------------------------------------------------------------------
# CI contract: tests run as RUN steps inside the image during docker build.
# -----------------------------------------------------------------------------

# Full CI sequence: lint+test all modules, validate DB migrations build.
ci:
	docker build -f db/Dockerfile .
	docker build -f cicd/Dockerfile .

# ruff for linting and pytest libs
install-build:
	python3 -m pip install -r requirements-build.txt

lint-common:
	ruff check common/src common/tests --config ruff.toml

lint-api:
	ruff check api/src api/tests --config ruff.toml

lint-backend:
	ruff check backend/src backend/tests --config ruff.toml

lint-idgw:
	ruff check idgw/src idgw/tests --config ruff.toml

lint-mcp:
	ruff check mcp/src mcp/tests --config ruff.toml

lint: lint-common lint-api lint-backend lint-idgw lint-mcp

test-common:
	PYTHONPATH=common/src pytest common/tests -v

test-api:
	PYTHONPATH=common/src:api/src pytest api/tests -v

test-backend:
	PYTHONPATH=common/src:backend/src pytest backend/tests -v

test-idgw:
	PYTHONPATH=common/src:idgw/src pytest idgw/tests -v

test-mcp:
	PYTHONPATH=common/src:mcp/src pytest mcp/tests -v

test: test-common test-api test-backend test-idgw test-mcp

# Exports AWS credentials to the local/aws.env file, run it when you need to refresh credentials for local compose services.
local-ada:
	@local/ada.sh

local-cli:
	PYTHONPATH="common/src:api/src:backend/src" python3 -m okta.tdi.external.api.client local/cli.env

local-up:
	@local/prisma.sh && docker compose -f local/compose.yaml up -d

local-logs:
	docker compose -f local/compose.yaml logs -f

local-down:
	docker compose -f local/compose.yaml down

local-plan:
	@infra/local_plan.sh

# Calls agent backend API to synthesize utterances using resources/synth_utterances_input.json as input,
# outputs to the app S3 bucket associated with the backend, please note the backend API must be reachable
# which is true for local runs but for deployed environments you may need to set SSH to the backend pod first.
# Example usage for local backend: make utterances-synth BACKEND_URL=http://localhost:8082
utterances-synth:
	cd support && PYTHONPATH=src:../common/src:../eval/src:../backend/src python3 -m okta.tdi.external.support.utterances synth $(BACKEND_URL)

# same as utterances-synth but also needs to specify skill_id to use as a foreign key (can be looked up from the DB, use 'Chat' skill)
utterances-ingest:
	cd support && PYTHONPATH=src:../common/src:../eval/src:../backend/src python3 -m okta.tdi.external.support.utterances ingest $(BACKEND_URL) $(SKILL_ID)