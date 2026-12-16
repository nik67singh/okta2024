"""
Copy pops-golden-v5 to a new dataset "PopsRouting" with an added
outputs.metadata.expected_skill = "People Team Knowledge" on every example.

Source: pops-golden-v5 (LangSmith dataset, dev instance)
Target: PopsRouting (new dataset, same instance)

Prerequisites:
    1. VPN on.
    2. Source the dev LangSmith env: source backend/agent/docs/newenv.env
    3. pops-golden-v5 dataset must exist in the dev LangSmith instance.

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals/backend/agent
    source docs/newenv.env
    ./.venv/bin/python evals/scripts/upload_pops_routing.py
"""

import os
import sys

from langsmith import Client
from langsmith.schemas import DataType

SOURCE_DATASET_NAME = "pops-golden-v5"
TARGET_DATASET_NAME = "PopsRouting"
TARGET_DATASET_DESC = (
    f"Copy of '{SOURCE_DATASET_NAME}' with outputs.metadata.expected_skill = "
    "'People Team Knowledge' added to every example, for routing evals."
)
EXPECTED_SKILL = "People Team Knowledge"

LS_ENDPOINT = os.environ.get("LANGSMITH_ENDPOINT", "").rstrip("/")
LS_API_KEY = os.environ.get("LANGSMITH_API_KEY", "")

if not LS_ENDPOINT or not LS_API_KEY:
    print("ERROR: LANGSMITH_ENDPOINT and LANGSMITH_API_KEY must be set.")
    print("  Run: source backend/agent/docs/newenv.env")
    sys.exit(1)


def main() -> None:
    client = Client(api_url=LS_ENDPOINT, api_key=LS_API_KEY)

    print(f"Reading source dataset '{SOURCE_DATASET_NAME}'…")
    source_ds = client.read_dataset(dataset_name=SOURCE_DATASET_NAME)
    examples = list(client.list_examples(dataset_id=source_ds.id))
    print(f"  Found {len(examples)} examples.")

    try:
        target_ds = client.read_dataset(dataset_name=TARGET_DATASET_NAME)
        print(f"Dataset '{TARGET_DATASET_NAME}' already exists (id={target_ds.id}).")
    except Exception:
        target_ds = client.create_dataset(
            dataset_name=TARGET_DATASET_NAME,
            description=TARGET_DATASET_DESC,
            data_type=DataType.kv,
        )
        print(f"Created dataset '{TARGET_DATASET_NAME}' (id={target_ds.id}).")

    inputs_list = []
    outputs_list = []
    metadata_list = []
    for ex in examples:
        inputs_list.append(ex.inputs or {})
        outputs = dict(ex.outputs or {})
        meta = dict(outputs.get("metadata") or {})
        meta["expected_skill"] = EXPECTED_SKILL
        outputs["metadata"] = meta
        outputs_list.append(outputs)
        metadata_list.append(ex.metadata or None)

    print(f"Uploading {len(inputs_list)} examples to '{TARGET_DATASET_NAME}'…")
    client.create_examples(
        dataset_id=target_ds.id,
        inputs=inputs_list,
        outputs=outputs_list,
        metadata=metadata_list,
    )

    print(f"\nDone. '{TARGET_DATASET_NAME}' now has {len(inputs_list)} examples.")
    print(f"View at: {LS_ENDPOINT.replace('/api', '')}/datasets/{target_ds.id}")


if __name__ == "__main__":
    main()
