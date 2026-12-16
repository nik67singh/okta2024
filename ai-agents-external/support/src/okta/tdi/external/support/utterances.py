import asyncio
import json
import sys
from dataclasses import asdict

from okta.tdi.external.backend.routes.v1.data import IngestUtterancesRequest
from okta.tdi.external.common.http import fetch_json, http_client


async def synth(url: str):
    try:
        total_size = 100
        utter_input = []
        with open("resources/synth_utterances_input.json", "r", encoding="utf-8") as f:
            utter_input = json.loads(f.read())["data"]
        endpoint = f"{url}/v1/data/synth/utterances"
        for it in utter_input:
            size = total_size - len(it["examples"])
            response = await fetch_json(endpoint, payload={"size": size, **it})
            print(response["message"])
    finally:
        await http_client().close()


async def ingest(url: str, skill_id: str):
    try:
        endpoint = f"{url}/v1/data/ingest/utterances"
        response = await fetch_json(endpoint, payload=asdict(IngestUtterancesRequest(skill_id=skill_id)))
        print(response["message"])
    finally:
        await http_client().close()


if __name__ == "__main__":
    if sys.argv[1] == "synth":
        asyncio.run(synth(sys.argv[2].strip()))
    elif sys.argv[1] == "ingest":
        asyncio.run(ingest(sys.argv[2].strip(), sys.argv[3].strip()))
    else:
        print("Usage:"
              "\n1. python3 -m utterances.py synth [backend base url, e.g. http://localhost:8002]"
              "\n2. python3 -m utterances.py ingest [backend base url, e.g. http://localhost:8002] [skill id]")
