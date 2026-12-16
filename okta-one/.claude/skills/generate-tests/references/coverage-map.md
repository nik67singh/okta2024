# Coverage map

The goal is maximum useful coverage without generating everything blindly: map the whole repo first, then let the user choose.

## 1. List the projects

From the repo root, find the deployable units and libraries:
- top-level folders with their own `pyproject.toml`, `requirements*.txt`, `package.json`, `Dockerfile`, `go.mod`;
- deploy configs (CI, helm/argo/terraform) that name hosts per environment.

Record each one's path, language/framework, size (file count) and environment hosts if found.

## 2. Scan each project with an Explore subagent (in parallel)

Use the Agent tool with `subagent_type: Explore` and breadth `medium` (`very thorough` for big backends), one per project. Subagents don't see this skill or CLAUDE.md, so put the rules in the prompt. Template:

```
READ-ONLY scan of <project path> in <repo>. Do not edit files, run tests or apps, install anything,
make network requests, or read .env / credentials / secrets. Use grep/find (ripgrep may be missing).
Report, with file:line for each item:
1. API routes: method, path, auth required or public, what it returns (status + body shape), error cases.
2. UI pages/routes: path, what a logged-out vs logged-in user sees (headings, buttons, inputs, roles/labels),
   redirects, error messages (exact strings).
3. Self-contained logic worth unit tests: pure functions, validators, parsers, policies (inputs -> outputs/errors).
4. Existing tests: where, what they cover, weak spots (skip-instead-of-fail, tautological asserts,
   expectations read from the implementation).
5. What would block tests: dependencies needed to import the code, import-time side effects
   (DB engines, load_dotenv, cloud clients), environments/hosts the UI/API needs.
Return <= 600 words.
```

Keep each result's detail out of the main conversation as far as possible: merge it into the files below and keep only the summary in chat.

## 3. Write the map

Write `<report_dir>/coverage-map.json` and a readable `coverage-map.md`:

```json
{
  "repo": "okta-one", "commit": "32581a4",
  "projects": [
    {
      "path": "api", "kind": "backend", "stack": "FastAPI, Python 3.12",
      "hosts": {"uat": "https://api.one.uat.atko.ai"},
      "areas": [
        {"id": "api-auth-entry", "title": "Auth entry points (login/callback/401)", "types": ["api"],
         "surfaces": 9, "existing": "in-process tests with fakes only", "gap": "deployed contract untested",
         "blocked": null, "effort": "S"},
        {"id": "api-title-rules", "title": "Thread title rules", "types": ["unit"], "surfaces": 2,
         "existing": "always mocked", "gap": "rules untested",
         "blocked": "needs observability + structlog (no venv)", "effort": "S"}
      ]
    }
  ]
}
```

- **An area is the unit the user picks:** one coherent group of behaviour, testable as one batch.
- `effort`: S (≤10 tests), M (≤30), L (more).
- `blocked`: say exactly what's missing (framework, dependency, network, credentials).

## 4. Let the user choose

Show a short table (project → area → types → gap → blocked/effort), then ask (multi-select):
- **"Which areas should I generate tests for now?"** Recommend high-value, unblocked areas first: public contracts, auth, untested logic.
- **"In what order?"** Only if they picked more than one: offer recommended order / as listed.

Generate the batches in that order, and confirm requirements per batch (SKILL.md step 4). Offer the remaining areas at the end.
