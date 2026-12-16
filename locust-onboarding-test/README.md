# Locust Onboarding

This repo contains files for onboarding an agent to the TDI Locust load testing framework.

```
locust/
├── load_profile.yml
├── query_methods.py
└── testdata/
    └── load_queries.json
.github/
 └── workflows/
     └── locust-deploy.yml
.env.locust.example    # committed template — copy to .env.locust (gitignored)
```

### `load_profile.yml`

Contains the basic configuration (agent slug, endpoints, etc.)

### `query_methods.py`

Contains the method used by test users to send queries.

### `load_queries.json`

Contains the queries sent to the agent.

### `locust-deploy.yml`

Contains a workflow for deploying the Locust instance.

### `.env.locust`

Contains environment variables for plugging into the Locust instance —
which agent is active, and where its assets live. This file is **local and
gitignored** (which agent you're pointed at is per-developer state, not
something to commit). `.env.locust.example` is the committed template;
`scripts/switch_agent.sh` copies from it automatically on first run.

## Getting Started

**Requirements:** access to the JFrog/AWS account `okta-bt-ia-devprod-cicd`.

### One-time setup

1. **Clone this repo.**

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```

3. **Install the `tdi-ai-testing` package via JFrog** — run these in the *same* terminal.
   See the [access setup doc](https://oktainc.atlassian.net/wiki/spaces/~712020568f4bb943304ee19c5a123ae40922f8/pages/1037075137/Pulling+tdi-ai-testing+from+TDI+Artifactory+JFrog+Local+Setup).
   ```bash
   ocm auth artifactory
   eval "$(ocm handler init)"
   pip install -r requirements.txt
   ```

4. **Configure the `./locust` folder** — point it at one of the sample configs:
   ```bash
   scripts/switch_agent.sh external_cs   # or: okta_one, template
   ```
   This copies that sample's `query_methods.py`, `load_profile.yml`, and
   `testdata/load_queries.json` into `./locust/`, updates `.env.locust`, and
   validates the result. `template` resets `./locust/` to a blank starting
   scaffold. See `scripts/` below for what each sample looks like and how to
   add a new one.

### Launch Locust locally

1. Run the preflight check (AWS SSO login + config validation + installed
   package version):
   ```bash
   scripts/preflight.sh
   ```
2. Make sure your working directory is the repo root (`locust-onboarding-test`).
3. Start Locust:
   ```bash
   tdi-locust combined
   ```
4. A browser will launch at http://0.0.0.0:8089/tests.
5. Run a small test load (1–5 requests, Stress mode).
6. To stop gracefully, press `Ctrl + C` in the running terminal.

## `scripts/`

| Script | What it does |
|---|---|
| `switch_agent.sh <name>` | Points `./locust/` + `.env.locust` at `_locust_<name>/` (or `template` for the blank scaffold), then validates. Replaces hand-copying a sample's 3 files. |
| `onboard_agent.sh <name> <none\|cookie>` | Scaffolds a new `_locust_<name>/` sample from the shared conventions, templating only what genuinely varies (host, endpoints, auth). Leaves clear `TODO`s for the real host/secrets/queries — it does not invent those. |
| `preflight.sh` | AWS SSO login + `tdi-locust validate` + installed package version, bundled before `tdi-locust combined`. |
| `check_deploy_workflow_drift.sh` | Checks `.github/workflows/locust-deploy.yml`'s `uses:` ref and `with:` inputs against `tdi-sdet-ia`'s current reusable workflow, so upstream changes surface before a deploy fails on them. |
| `aws_sso_login.sh` | AWS SSO login against `okta-bt-ia-devprod-cicd` (used by the two scripts above). |

## `.claude/skills/`

Claude Code users get these wrapped as conversational skills — say the trigger
phrase, or invoke the slash command directly:

| Skill | Trigger phrases | Slash command | Backs |
|---|---|---|---|
| `switch-locust-agent` | "switch to okta_one", "switch to external_cs", "reset locust to blank", "reset the active agent" | `/switch-locust-agent <name>` | `switch_agent.sh` |
| `onboard-locust-agent` | "onboard a new agent to locust", "add load testing for [bot]", "set up locust for a new bot" | `/onboard-locust-agent` | `onboard_agent.sh` |
| `locust-preflight` | "get ready to run locust", "preflight check", "preflight locust" | `/locust-preflight` | `preflight.sh` |
| `pr-reviewer` | "staff engineer review this", "lead engineer review this PR", "senior review this" | `/pr-reviewer [target]` | — asks first whether to switch to Opus, then reviews for architecture/design judgment (approach, blast radius, maintainability, testing strategy, consistency) rather than line-level bugs. Distinct from the built-in `/code-review`. |

Each skill's `SKILL.md` documents its own trigger phrases in full under "How to
trigger this skill" — the table above is a quick index, not the source of truth.

### Deploy to the remote Locust instance

Commit your changes, open a PR, then run the GitHub workflow to update the remote Locust instance:

- **First-time deployment or infrastructure change:** check *"Auto-approve Terraform apply"*.
- **Continuous updates to the Locust image:** check *"Skip Terraform apply (only build + ECS redeploy)"*.
