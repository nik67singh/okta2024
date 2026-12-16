"""
Copy a LangSmith dataset from the dev instance to the UAT instance, unchanged.

Source: dev LangSmith (backend/agent/docs/newenv.env)
Target: UAT LangSmith (backend/agent/docs/newenv.uat.env)

Convenience wrapper around copy_dataset_to_env.py with source=dev, target=UAT hardcoded.
Use copy_dataset_to_env.py directly for any other env pair.

Prerequisites:
    1. VPN on.
    2. backend/agent/docs/newenv.env (dev) and newenv.uat.env (UAT) must exist.

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals
    python3 backend/agent/evals/scripts/copy_dataset_to_uat.py PopsRouting
    python3 backend/agent/evals/scripts/copy_dataset_to_uat.py PopsRouting --as PopsRoutingUAT
"""

import sys
from pathlib import Path

from langsmith import Client
from langsmith.schemas import DataType

_AGENT_DIR = Path(__file__).resolve().parent.parent.parent  # evals/scripts/ -> evals/ -> agent/
DEV_ENV_FILE = _AGENT_DIR / "docs/newenv.env"
UAT_ENV_FILE = _AGENT_DIR / "docs/newenv.uat.env"


def _parse_env_file(path: Path) -> dict:
    out = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or not line.startswith("export "):
            continue
        line = line[len("export "):]
        if "=" not in line:
            continue
        k, _, v = line.partition("=")
        v = v.strip()
        if v.startswith('"'):
            v = v[1:v.find('"', 1)] if v.find('"', 1) != -1 else v[1:]
        elif v.startswith("'"):
            v = v[1:v.find("'", 1)] if v.find("'", 1) != -1 else v[1:]
        else:
            v = v.split("#", 1)[0].strip()
        if v:
            out[k] = v
    return out


def _client_from_env_file(path: Path) -> Client:
    env = _parse_env_file(path)
    return Client(api_url=env["LANGSMITH_ENDPOINT"], api_key=env["LANGSMITH_API_KEY"])


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python3 copy_dataset_to_uat.py <dataset_name> [--as <target_name>]")
        sys.exit(1)

    source_name = sys.argv[1]
    target_name = source_name
    if "--as" in sys.argv:
        target_name = sys.argv[sys.argv.index("--as") + 1]

    dev_client = _client_from_env_file(DEV_ENV_FILE)
    uat_client = _client_from_env_file(UAT_ENV_FILE)

    print(f"Reading source dataset '{source_name}' from dev LangSmith…")
    source_ds = dev_client.read_dataset(dataset_name=source_name)
    examples = list(dev_client.list_examples(dataset_id=source_ds.id))
    print(f"  Found {len(examples)} examples.")

    try:
        target_ds = uat_client.read_dataset(dataset_name=target_name)
        print(f"Dataset '{target_name}' already exists on UAT (id={target_ds.id}).")
    except Exception:
        target_ds = uat_client.create_dataset(
            dataset_name=target_name,
            description=source_ds.description or f"Copied from dev dataset '{source_name}'.",
            data_type=DataType.kv,
        )
        print(f"Created dataset '{target_name}' on UAT (id={target_ds.id}).")

    inputs_list = [ex.inputs or {} for ex in examples]
    outputs_list = [ex.outputs or {} for ex in examples]
    metadata_list = [ex.metadata or None for ex in examples]

    print(f"Uploading {len(inputs_list)} examples to UAT dataset '{target_name}'…")
    uat_client.create_examples(
        dataset_id=target_ds.id,
        inputs=inputs_list,
        outputs=outputs_list,
        metadata=metadata_list,
    )

    print(f"\nDone. UAT dataset '{target_name}' now has {len(inputs_list)} examples.")


if __name__ == "__main__":
    main()
