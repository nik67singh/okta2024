# Okta One CLI

A CLI to manage and interact with the Okta One agent locally, exposed as the `okta-one` command.

## Install

From the `okta_one_cli` directory, create a virtual environment and install in editable mode:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Or with `pipx`:

```bash
pipx install .
```

> **Developers:** the editable install (`-e`) is a requirement, not a convenience. Every `dev` subcommand (`bootstrap`, `launch`, `stop`, `status`) locates sibling services (`backend/agent`, `api`, `frontend`, `.vscode`) by walking up from this package's own file location to the monorepo root. That traversal only resolves correctly when the CLI is installed editable from inside a checkout of this repo — a standard, non-editable install (e.g. into `site-packages`) copies the source elsewhere and breaks it, since there's no sibling `backend/`, `api/`, or `frontend/` to find. Commands that only use the saved `~/.okta-one/config.json` (`connect`, `login`, `chat`, `logout`, `connectors`) aren't affected, but they depend on a successful `dev bootstrap` run first.

## Quick start — chat with a local agent

Follow these steps in order to go from zero to a running conversation:

```
1. dev bootstrap — configure env vars once
2. dev launch    — start Docker containers
3. connect       — point the CLI at your local stack
4. login         — authenticate with Okta
5. chat          — start chatting
6. dev stop      — shut everything down when done
```

### 1. Dev bootstrap

Discovers which environment variables to configure from the sample/example files in the repo, pre-populates values from any `.env` files it finds, prompts you to confirm or override each one, then saves the result to a local config file. Run this once before anything else.

```bash
okta-one dev bootstrap
```

**How it works:**

1. **Variable discovery** — The managed variable list is built from the two template files committed to the repo (first file wins on duplicate keys):
   - `backend/agent/env.sample`
   - `api/.env.example`

2. **Value pre-population** — Actual values are loaded in order from your local (gitignored) env files, with each subsequent file overriding the previous:
   - `backend/agent/.env`
   - `backend/agent/.env.local`
   - `api/.env`
   - `api/.env.local`

3. **Saved config layer** — If you have already bootstrapped before, your previously saved answers are layered on top as the prompt defaults.

4. **Interactive prompts** — You are shown every variable with its resolved default. Press Enter to accept it, or type a new value.

The result is saved to `~/.okta-one/config.json`. Re-running prompts for confirmation before overwriting saved values.

### 2. Dev launch

Starts the full local stack as Docker containers: Redis, the LangGraph agent, the FastAPI server, and a local Postgres container by default. Requires Docker to be running.

```bash
okta-one dev launch              # default: --db local
okta-one dev launch agent        # relaunch only the agent container
okta-one dev launch api          # relaunch only the API container
okta-one dev launch frontend     # relaunch only the frontend container
okta-one dev launch --db online  # use AWS RDS instead of local Postgres
okta-one dev launch --db-sync    # sync AWS RDS into local Postgres, then exit
```

All existing `dev launch` options still apply when a target is provided, for example `okta-one dev launch agent --db online` or `okta-one dev launch frontend --no-terminal-logs`.

During startup you will be asked:
- Whether to attach a VS Code debugger to the Agent (port `5679`)
- Whether to attach a VS Code debugger to the API (port `5678`)
- Whether to launch the frontend service (port `3000`)

#### VS Code debugger setup

Before using the debugger option, add the launch configurations to your workspace. Choose one of two ways:

**Option A — copy the entire file** (if you don't have a `.vscode/launch.json` yet):

```bash
cp okta_one_cli/vscode_config/launch.json .vscode/launch.json
```

**Option B — merge into your existing `launch.json`:**

Open `okta_one_cli/vscode_config/launch.json` and copy the `Docker: Attach to Agent` and `Docker: Attach to API` configuration objects into the `configurations` array of your own `.vscode/launch.json`.

Once the containers are running with debug enabled, open the **Run and Debug** panel in VS Code (`⇧⌘D`) and select **Docker: Attach to Agent** (port `5679`) or **Docker: Attach to API** (port `5678`). Wait for the container logs to show that the debugger is ready before attaching.

Logs for each container open in new Terminal tabs automatically (macOS only).

`dev launch` ignores any `USE_LOCAL_DB` value saved by `dev bootstrap`; database selection is controlled only by `--db`:

- `--db local` (default) starts the local Postgres container and forces the agent to use it.
- `--db online` skips local Postgres and uses AWS RDS with the saved AWS/DB bootstrap configuration.
- `--db-sync` performs a best-effort hard copy from AWS RDS into local Postgres, saves `db_last_sync` in `~/.okta-one/config.json` on success, and exits without launching the app stack.

When using the local DB, `dev launch` automatically attempts one sync only if `db_last_sync` is not present. Sync requires `DEV_DB_URL` (a `postgresql://` connection string to the dev Aurora DB) to be set in the agent `.env` — it's optional, and if unset/empty, startup continues with a warning and an empty local database (no seeded skills).

| Service   | Port |
|-----------|------|
| API       | 8000 |
| Agent (LangGraph) | 2024 |
| Redis     | 6379 |
| Postgres (local DB only) | 5433 |
| Frontend (optional) | 3000 |

### 3. Connect

Sets the active API URL the CLI will talk to. After `dev launch`, point it at your local stack:

```bash
okta-one connect
```

To target a remote API instead, pass the server URL explicitly:

```bash
okta-one connect --remote https://your-api.example.com
```

### 4. Login

Authenticates with Okta via PKCE and saves an access token locally. The agent API must already be running (`okta-one dev launch`).

```bash
okta-one login
```

Opens a browser window for Okta login, listens for the OAuth callback on `localhost:8765`, and exchanges the code with the API. The saved token is used automatically by `chat`.

### 5. Chat

The recommended way to chat is interactive mode. Just run:

```bash
okta-one chat
```

This opens a live REPL where you can have a back-and-forth conversation with the agent. Your thread is saved automatically, so the next time you run `chat` it resumes right where you left off.

| Command | Effect |
|---------|--------|
| `/new`  | Start a fresh conversation thread |
| `/exit` or `/quit` | Exit the chat |

**Prefer a quick one-liner instead?** Pass `-m` to send a single message and exit:

```bash
okta-one chat -m "Who has access to the Salesforce app?"
```

To continue a specific thread by ID, add `-t`:

```bash
okta-one chat -m "Can you summarize that?" -t <thread-id>
```

To print the raw JSON response instead of formatted output, add `-d`:

```bash
okta-one chat -m "Who has access to Salesforce?" -d
```

### 6. Dev stop

Stops all running Okta One containers.

```bash
okta-one dev stop
```

To fully reset the local environment — stop and remove the containers, remove the images and named volumes `dev launch` created, and delete the saved config at `~/.okta-one/config.json` — use `--clean`:

```bash
okta-one dev stop --clean
```

You'll be asked to confirm, since afterward you'll need to run `okta-one dev bootstrap` again before the next `dev launch`.

---

## All commands

| Command | Description |
|---------|-------------|
| `connect` | Set the active API URL (local by default, or remote with `--remote`) |
| `login` | Authenticate with Okta and save access token |
| `logout` | Revoke server-side session and delete local credentials |
| `chat` | Chat with the agent (interactive or one-shot) |
| `connectors` | List and link available connectors |
| `dev` | Developer-only and environment commands (see `dev bootstrap`, `dev launch`, `dev stop`, `dev status`) |

---

### `logout`

Revokes the server-side session and deletes the locally saved access token.

```bash
okta-one logout
```

---

### `connectors`

Lists available connectors and their connection status.

```bash
okta-one connectors
```

To link a connector by ID (opens a browser consent flow):

```bash
okta-one connectors --add <connector-id>
```

---

### `dev`

Always requires a subcommand.

```bash
okta-one dev bootstrap
okta-one dev launch
okta-one dev stop
okta-one dev status
```

`bootstrap` configures environment variables and saves them to the local config file — see [step 1 of the quick start](#1-dev-bootstrap) above for full details.

`launch` starts the local Docker stack — see [step 2 of the quick start](#2-dev-launch) above for full details and flags.

`stop` stops all running Okta One containers — see [step 6 of the quick start](#6-dev-stop) above for full details and flags.

`status` checks AWS connectivity using the `AWS_PROFILE` and `AWS_REGION` saved in the agent's `.env` file. Developer-only, not needed for regular CLI usage.

---

## Prerequisites

- Docker Desktop running
- Python 3.12+
- AWS CLI configured with a valid SSO profile (only required for `dev launch --db online` or DB sync)
- `.env` files at `backend/agent/.env` and/or `api/.env` (optional — bootstrap pre-populates from them if present, otherwise defaults come from the sample/example files)
