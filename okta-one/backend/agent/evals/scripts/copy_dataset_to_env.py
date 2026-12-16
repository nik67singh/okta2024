"""
Copy a LangSmith dataset from one env's LangSmith instance to another's,
unchanged. Generalizes copy_dataset_to_uat.py to any source/target env file.

Both --from and --to are required and explicit — no default source/target —
so a prod destination can never be hit by accident.

Prerequisites:
    1. VPN on.
    2. Both source and target LangSmith env files must exist under backend/agent/docs/.
       Env files carry LANGSMITH_ENDPOINT and LANGSMITH_API_KEY for each instance.

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals
    # Copy kota-golden-v2 from dev → prod
    python3 backend/agent/evals/scripts/copy_dataset_to_env.py kota-golden-v2 \
        --from backend/agent/docs/newenv.env \
        --to backend/agent/docs/newenv.prod.env

    # Copy with a different name on the target
    python3 backend/agent/evals/scripts/copy_dataset_to_env.py PopsRouting --as PopsRoutingUAT \
        --from backend/agent/docs/newenv.env --to backend/agent/docs/newenv.uat.env
"""

import argparse
import sys
from pathlib import Path

from langsmith import Client
from langsmith.schemas import DataType

_AGENT_DIR = Path(__file__).resolve().parent.parent.parent  # evals/scripts/ -> evals/ -> agent/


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset_name", help="Dataset name to copy")
    parser.add_argument("--as", dest="target_name", default=None,
                         help="Target dataset name if different from source")
    parser.add_argument("--from", dest="from_env", required=True,
                         help="Path to source env file (e.g. backend/agent/docs/newenv.env)")
    parser.add_argument("--to", dest="to_env", required=True,
                         help="Path to target env file (e.g. backend/agent/docs/newenv.prod.env)")
    args = parser.parse_args()

    source_name = args.dataset_name
    target_name = args.target_name or source_name
    from_path = Path(args.from_env)
    to_path = Path(args.to_env)

    if not from_path.exists():
        print(f"ERROR: source env file not found: {from_path}")
        sys.exit(1)
    if not to_path.exists():
        print(f"ERROR: target env file not found: {to_path}")
        sys.exit(1)

    source_client = _client_from_env_file(from_path)
    target_client = _client_from_env_file(to_path)

    print(f"Reading source dataset '{source_name}' from {from_path.name}…")
    source_ds = source_client.read_dataset(dataset_name=source_name)
    examples = list(source_client.list_examples(dataset_id=source_ds.id))
    print(f"  Found {len(examples)} examples.")

    try:
        target_ds = target_client.read_dataset(dataset_name=target_name)
        print(f"Dataset '{target_name}' already exists in {to_path.name} (id={target_ds.id}).")
        print("  Refusing to overwrite — pass a different --as name, or delete it first if you "
              "intend to replace it.")
        sys.exit(1)
    except Exception:
        target_ds = target_client.create_dataset(
            dataset_name=target_name,
            description=source_ds.description or f"Copied from '{from_path.name}' dataset '{source_name}'.",
            data_type=DataType.kv,
        )
        print(f"Created dataset '{target_name}' in {to_path.name} (id={target_ds.id}).")

    inputs_list = [ex.inputs or {} for ex in examples]
    outputs_list = [ex.outputs or {} for ex in examples]
    metadata_list = [ex.metadata or None for ex in examples]

    print(f"Uploading {len(inputs_list)} examples to '{target_name}' in {to_path.name}…")
    target_client.create_examples(
        dataset_id=target_ds.id,
        inputs=inputs_list,
        outputs=outputs_list,
        metadata=metadata_list,
    )

    print(f"\nDone. '{target_name}' in {to_path.name} now has {len(inputs_list)} examples.")


if __name__ == "__main__":
    main()
