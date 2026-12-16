"""
Migrate datasets (with all examples) and/or prompts from one LangSmith instance
to another.

Edit the Configuration section below with your source and target LangSmith
credentials before running.

Prerequisites:
    1. VPN on.
    2. API keys for both source and target LangSmith instances
       (find them in the respective LangSmith UI under Settings → API Keys).

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals/backend/agent
    # Migrate a single dataset by name
    ./.venv/bin/python evals/scripts/migrate_datasets.py <dataset_name>

    # Migrate all datasets whose name contains a substring
    ./.venv/bin/python evals/scripts/migrate_datasets.py --pattern:<text>

    # Migrate all prompts listed in prompts_to_be_migrated below
    ./.venv/bin/python evals/scripts/migrate_datasets.py --prompts

Configuration — fill in OLD_* and NEW_* variables in the section below before running.
"""

import sys
import requests

# ---------------------------------------------------------------------------
# Configuration — fill in before running
# ---------------------------------------------------------------------------

OLD_LANGSMITH_ENDPOINT  = ""   # e.g. https://langsmith-old.atko.ai/api
OLD_LANGSMITH_API_KEY   = ""   # API key for the source instance
OLD_LANGSMITH_TENANT_ID = ""   # x-tenant-id header; leave "" if not used

NEW_LANGSMITH_ENDPOINT  = "https://langsmith.dev.atko.ai/api"
NEW_LANGSMITH_API_KEY   = ""   # API key for the target instance
NEW_LANGSMITH_TENANT_ID = ""   # x-tenant-id header; leave "" if not used

# ---------------------------------------------------------------------------
# Prompts to migrate (add repo_handle strings here)
# ---------------------------------------------------------------------------
prompts_to_be_migrated: list[str] = [
    "legal-escalation-dlc-negotiation-agent-sytem-prompt",
    "legal-partner-agent-sytem-prompt",
    "legal-product-marketing-ip-agent-sytem-prompt",
    "legal-general-agent-sytem-prompt",
    "legal-public-sector-agent-sytem-prompt",
    "legal-escalation-procurement-agent-sytem-prompt",
    "compliance-ethics-legal-system-prompt",
    "legal-out-of-scope-agent-sytem-prompt",
    "legal-escalation-dlc-interpretation-agent-sytem-prompt",
    "legal-privacy-agent-sytem-prompt",
    "ssd-test-response",
    "legal-escalation-rfpio-agent-sytem-prompt",
    "sales-legal-sys-prompt",
    "equity-compensation-system-prompt",
    "legal-escalation-confidential-agent-sytem-prompt",
    "legal-escalation-urgent-agent-sytem-prompt",
]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _old_headers() -> dict:
    h = {"Content-Type": "application/json", "x-api-key": OLD_LANGSMITH_API_KEY}
    if OLD_LANGSMITH_TENANT_ID:
        h["x-tenant-id"] = OLD_LANGSMITH_TENANT_ID
    return h


def _new_headers() -> dict:
    h = {"Content-Type": "application/json", "x-api-key": NEW_LANGSMITH_API_KEY}
    if NEW_LANGSMITH_TENANT_ID:
        h["x-tenant-id"] = NEW_LANGSMITH_TENANT_ID
    return h


def _old_url(path: str) -> str:
    return f"{OLD_LANGSMITH_ENDPOINT.rstrip('/')}/v1{path}"


def _new_url(path: str) -> str:
    return f"{NEW_LANGSMITH_ENDPOINT.rstrip('/')}/v1{path}"


# ---------------------------------------------------------------------------
# Fetch
# ---------------------------------------------------------------------------

def fetch_old_dataset(dataset_name: str) -> dict | None:
    """Find dataset by name in the old LangSmith instance. Returns the dataset dict or None."""
    resp = requests.get(
        _old_url("/datasets"),
        headers=_old_headers(),
        params={"limit": 100},
        timeout=30,
    )
    resp.raise_for_status()
    datasets = resp.json()
    for ds in datasets:
        if ds.get("name") == dataset_name:
            return ds
    return None


def fetch_old_datasets_matching(pattern: str) -> list:
    """Return all datasets from the old LangSmith whose name contains pattern (case-insensitive)."""
    all_datasets = []
    offset = 0
    while True:
        resp = requests.get(
            _old_url("/datasets"),
            headers=_old_headers(),
            params={"limit": 100, "offset": offset},
            timeout=30,
        )
        resp.raise_for_status()
        page = resp.json()
        if not page:
            break
        all_datasets.extend(page)
        if len(page) < 100:
            break
        offset += len(page)
    return [ds for ds in all_datasets if pattern.lower() in ds.get("name", "").lower()]


def fetch_old_examples(dataset_id: str) -> list:
    """Fetch all examples for a dataset from the old LangSmith instance."""
    examples = []
    offset = 0
    while True:
        resp = requests.get(
            _old_url("/examples"),
            headers=_old_headers(),
            params={"dataset": dataset_id, "limit": 100, "offset": offset},
            timeout=30,
        )
        resp.raise_for_status()
        page = resp.json()
        if not page:
            break
        examples.extend(page)
        if len(page) < 100:
            break
        offset += len(page)
    return examples


# ---------------------------------------------------------------------------
# Insert
# ---------------------------------------------------------------------------

def insert_new_dataset(old_dataset: dict) -> bool:
    """Create the dataset + all its examples in the new LangSmith instance."""
    name        = old_dataset["name"]
    description = old_dataset.get("description", "")
    dataset_id  = old_dataset["id"]

    # 1. Create dataset
    resp = requests.post(
        _new_url("/datasets"),
        headers=_new_headers(),
        json={"name": name, "description": description, "data_type": "kv"},
        timeout=30,
    )
    if resp.status_code == 409:
        print(f"  Dataset '{name}' already exists in new LangSmith — skipping creation.")
        # Fetch its id so we can still upload examples
        resp2 = requests.get(_new_url("/datasets"), headers=_new_headers(), params={"limit": 100}, timeout=30)
        resp2.raise_for_status()
        new_ds_id = next((d["id"] for d in resp2.json() if d["name"] == name), None)
        if not new_ds_id:
            print("  Could not resolve existing dataset id.")
            return False
    else:
        resp.raise_for_status()
        new_ds_id = resp.json()["id"]
        print(f"  Created dataset '{name}' (id={new_ds_id})")

    # 2. Fetch examples from old instance
    print(f"  Fetching examples from old LangSmith …")
    examples = fetch_old_examples(dataset_id)
    print(f"  Found {len(examples)} examples.")

    if not examples:
        return True

    # 3. Upload examples in batches of 50
    batch_examples = []
    for ex in examples:
        entry: dict = {"dataset_id": new_ds_id, "inputs": ex.get("inputs", {})}
        if ex.get("outputs"):
            entry["outputs"] = ex["outputs"]
        if ex.get("metadata"):
            entry["metadata"] = ex["metadata"]
        batch_examples.append(entry)

    for i in range(0, len(batch_examples), 50):
        batch = batch_examples[i : i + 50]
        resp = requests.post(
            _new_url("/examples/bulk"),
            headers=_new_headers(),
            json=batch,
            timeout=60,
        )
        resp.raise_for_status()
        print(f"  Uploaded examples {i + 1}–{i + len(batch)}")

    return True


# ---------------------------------------------------------------------------
# Prompt migration (uses LangSmith SDK pull_prompt / push_prompt)
# ---------------------------------------------------------------------------

def _old_ls_client():
    from langsmith import Client
    return Client(api_url=OLD_LANGSMITH_ENDPOINT, api_key=OLD_LANGSMITH_API_KEY)


def _new_ls_client():
    from langsmith import Client
    return Client(api_url=NEW_LANGSMITH_ENDPOINT, api_key=NEW_LANGSMITH_API_KEY)


def _fetch_old_prompt_meta_map() -> dict:
    """Return {repo_handle: Prompt} for all prompts in the old LangSmith instance."""
    old_client = _old_ls_client()
    meta_map = {}
    offset = 0
    while True:
        result = list(old_client.list_prompts(limit=100, offset=offset))
        _, page = result[0]
        for p in page:
            meta_map[p.repo_handle] = p
        if len(page) < 100:
            break
        offset += len(page)
    return meta_map


def migrate_prompt(repo_handle: str, meta_map: dict | None = None) -> None:
    """Pull a prompt from the old LangSmith instance and push it to the new one.

    Preserves the repo handle, description, readme, and tags from the old repo.
    Creates a single new commit on the new instance containing the latest manifest.
    ``meta_map`` is the cached result of _fetch_old_prompt_meta_map(); if omitted
    it is fetched on demand (slower for bulk runs).
    """
    print(f"Migrating prompt: '{repo_handle}'")
    old_client = _old_ls_client()
    new_client = _new_ls_client()

    if meta_map is None:
        meta_map = _fetch_old_prompt_meta_map()

    meta = meta_map.get(repo_handle)
    if meta is None:
        print(f"  Prompt '{repo_handle}' not found in old LangSmith.")
        return

    # Pull the latest committed prompt object.
    try:
        prompt_obj = old_client.pull_prompt(repo_handle)
    except Exception as exc:
        print(f"  Failed to pull '{repo_handle}': {exc}")
        return

    print(f"  Pulled '{repo_handle}' ({type(prompt_obj).__name__}, "
          f"commits={meta.num_commits})")

    # Push to new instance — creates the repo if it doesn't exist yet.
    try:
        commit_url = new_client.push_prompt(
            repo_handle,
            object=prompt_obj,
            description=meta.description or "",
            readme=meta.readme or "",
            tags=list(meta.tags or []),
        )
        print(f"  Pushed to new LangSmith: {commit_url}")
    except Exception as exc:
        # 409 "Nothing to commit" means the content is already identical — treat as success.
        if "Nothing to commit" in str(exc):
            print(f"  Already up-to-date on new LangSmith (no changes since last push).")
        else:
            print(f"  Failed to push '{repo_handle}': {exc}")
            return

    print(f"Prompt '{repo_handle}' successfully migrated.")


def migrate_all_prompts() -> None:
    if not prompts_to_be_migrated:
        print("prompts_to_be_migrated is empty — nothing to migrate.")
        return
    print(f"Migrating {len(prompts_to_be_migrated)} prompt(s): "
          f"{', '.join(prompts_to_be_migrated)}")
    # Fetch metadata once; reuse across all prompts to avoid N round-trips.
    meta_map = _fetch_old_prompt_meta_map()
    print(f"  Found {len(meta_map)} prompts in old LangSmith.")
    for handle in prompts_to_be_migrated:
        migrate_prompt(handle, meta_map=meta_map)


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

def migrate_dataset(dataset_name: str) -> None:
    print(f"Migrating dataset: '{dataset_name}'")

    old_dataset = fetch_old_dataset(dataset_name)
    if not old_dataset:
        print(f"Dataset '{dataset_name}' not found in the old LangSmith.")
        return

    print(f"  Found dataset (id={old_dataset['id']}, examples={old_dataset.get('example_count', '?')})")

    success = insert_new_dataset(old_dataset)

    if success:
        print(f"Dataset '{dataset_name}' successfully migrated.")
    else:
        print(f"Failed to migrate dataset '{dataset_name}'.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python migrateDatasets.py <dataset_name_or_pattern>")
        print("       Use --pattern:<text> to migrate all datasets matching a substring.")
        print("       Use --prompts to migrate all entries in prompts_to_be_migrated.")
        print("       Example: python migrateDatasets.py --pattern:legal")
        print("       Example: python migrateDatasets.py --prompts")
        sys.exit(1)

    arg = sys.argv[1]
    if arg == "--prompts":
        migrate_all_prompts()
    elif arg.startswith("--pattern:"):
        pattern = arg[len("--pattern:"):]
        datasets = fetch_old_datasets_matching(pattern)
        if not datasets:
            print(f"No datasets found matching '{pattern}'.")
            sys.exit(0)
        print(f"Found {len(datasets)} dataset(s) matching '{pattern}':")
        for ds in datasets:
            print(f"  - {ds['name']}")
        for ds in datasets:
            migrate_dataset(ds["name"])
    else:
        migrate_dataset(arg)
