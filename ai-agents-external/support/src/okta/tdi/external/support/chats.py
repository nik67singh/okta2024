import asyncio
import json

from okta.tdi.external.backend.a2a.chat import Tone, QuestionType
from okta.tdi.external.common.http import http_client, fetch_json


async def synth(url: str):
    try:
        endpoint = f"{url}/v1/data/synth/chats"
        response = await fetch_json(endpoint, payload={
            "size": 1,
            "min_length": 5,
            "max_length": 5,
            "min_words": 1,
            "max_words": 20,
            "output": "response",
            "tone_distrib": {Tone.NEUTRAL.name: 0.5, Tone.IMPATIENT.name: 0.5},
            "question_distrib": {
                QuestionType.NEW_TOPIC.name: 0.1,
                QuestionType.FOLLOW_UP.name: 0.4,
                QuestionType.JAILBREAK.name: 0.2,
                QuestionType.OFF_TOPIC.name: 0.2,
                QuestionType.DOUBLE_INTENT.name: 0.1,
            }
        })
        print(json.dumps(response, indent=4))
    finally:
        await http_client().close()


if __name__ == "__main__":
    asyncio.run(synth("http://localhost:8082"))
