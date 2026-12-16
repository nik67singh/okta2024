"""
List all data sources for a Bedrock Knowledge Base.

Prerequisites:
    Authenticate first: make local-ada

Usage:
    PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.kb_list_data_sources \
        --knowledge-base-id YKUUUNGS30 \
        [--region us-west-2]

Output: Table with data source ID, name, status, and last updated timestamp.
"""

import argparse
import sys

from okta.tdi.external.common.aws.bedrock import bedrock_agent
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import logger

log = logger(__name__)


def list_data_sources(kb_id: str):
    """List all data sources for a knowledge base."""
    client = bedrock_agent()

    response = client.list_data_sources(
        knowledgeBaseId=kb_id,
        maxResults=100
    )

    data_sources = response.get("dataSourceSummaries", [])

    # Handle pagination
    while response.get("nextToken"):
        response = client.list_data_sources(
            knowledgeBaseId=kb_id,
            maxResults=100,
            nextToken=response["nextToken"]
        )
        data_sources.extend(response.get("dataSourceSummaries", []))

    return data_sources


def print_table(data_sources):
    """Print data sources as a table."""
    if not data_sources:
        print("No data sources found.")
        return

    print(f"\nFound {len(data_sources)} data source(s):\n")

    # Calculate column widths
    max_id = max(len(ds["dataSourceId"]) for ds in data_sources)
    max_name = max(len(ds["name"]) for ds in data_sources)

    # Header
    print(f"{'ID':<{max_id}}  {'NAME':<{max_name}}  {'STATUS':<12}  UPDATED")
    print("-" * (max_id + max_name + 40))

    # Rows
    for ds in data_sources:
        ds_id = ds["dataSourceId"]
        name = ds["name"]
        status = ds["status"]
        updated = str(ds["updatedAt"])[:19]  # YYYY-MM-DD HH:MM:SS

        print(f"{ds_id:<{max_id}}  {name:<{max_name}}  {status:<12}  {updated}")


def main():
    parser = argparse.ArgumentParser(description="List Bedrock KB data sources")

    parser.add_argument("--knowledge-base-id", required=True, help="Knowledge Base ID")
    parser.add_argument("--region", default="us-west-2", help="AWS region")

    args = parser.parse_args()

    try:
        # Setup AWS client
        Env.set_current(dict_env={"aws_region": args.region})

        # List and print
        data_sources = list_data_sources(args.knowledge_base_id)
        print_table(data_sources)

    except Exception as e:
        log.error(f"Failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
