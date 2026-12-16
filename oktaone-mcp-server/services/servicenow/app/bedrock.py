"""Direct boto3 Bedrock structured-output runnable (replaces langchain-aws).

`BedrockStructuredRunnable` reproduces the one capability we used from
`ChatBedrockConverse.with_structured_output(...)`: send a system+human prompt to a
Bedrock model via the Converse API and get back a validated Pydantic object. It does
this by exposing a single forced tool (`toolChoice`) whose input schema is the target
model's JSON schema, then validating the returned `toolUse.input`.

The `.invoke(messages)` signature is kept identical to the langchain runnable
(`messages` is a list of `(role, text)` tuples), so `discover()` and the extraction
call — and all their tests, which mock `.invoke` — are unchanged.
"""

from typing import Any

import boto3
import structlog
from botocore.config import Config
from pydantic import BaseModel

logger = structlog.get_logger(__name__)


# botocore defaults are connect=60s / read=60s with no real ceiling on a hung
# socket. A cold/slow Bedrock call would otherwise block a whole request for ~60s
# (the symptom we saw). Cap it well below that and let adaptive retries handle
# transient throttling.
_DEFAULT_BOTO_CONFIG = Config(
    connect_timeout=3,
    read_timeout=20,
    retries={"max_attempts": 2, "mode": "adaptive"},
)


def build_bedrock_client(region: str, config: Config | None = None) -> Any:
    """Construct a bedrock-runtime client with sane timeouts/retries."""
    return boto3.client("bedrock-runtime", region_name=region, config=config or _DEFAULT_BOTO_CONFIG)


def _deref(schema: dict) -> dict:
    """Inline local `#/$defs/...` refs so the tool input schema has no $ref/$defs.

    Pydantic emits `$defs` + `$ref` for nested models (e.g. Candidate inside
    FormClassification). Inlining keeps the schema self-contained and avoids any
    ambiguity in how the Converse/Anthropic layer resolves references.
    """
    defs = schema.get("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str) and ref.startswith("#/$defs/"):
                return resolve(defs[ref.split("/")[-1]])
            return {k: resolve(v) for k, v in node.items() if k != "$defs"}
        if isinstance(node, list):
            return [resolve(x) for x in node]
        return node

    return resolve({k: v for k, v in schema.items() if k != "$defs"})


def _to_converse(messages: list[tuple[str, str]]) -> tuple[list[dict], list[dict]]:
    """Split (role, text) tuples into Converse `system` blocks and `messages` blocks."""
    system: list[dict] = []
    turns: list[dict] = []
    for role, text in messages:
        if role == "system":
            system.append({"text": text})
        else:  # "human"/"user" (and any other role) -> a user turn
            turns.append({"role": "user", "content": [{"text": text}]})
    return system, turns


class BedrockStructuredRunnable:
    """Invoke a Bedrock model and validate its forced tool output into `model`.

    Drop-in for `model.with_structured_output(model)`: `.invoke(messages)` returns a
    validated instance of `model`, or raises (errors propagate, matching prior behavior).
    """

    def __init__(
        self,
        client: Any,
        model_id: str,
        model: type[BaseModel],
        *,
        tool_name: str,
        tool_description: str = "",
        max_tokens: int = 600,
    ) -> None:
        self._client = client
        self._model_id = model_id
        self._model = model
        self._tool_name = tool_name
        self._tool_description = tool_description or f"Return a {model.__name__}."
        self._max_tokens = max_tokens
        self._schema = _deref(model.model_json_schema())

    def invoke(self, messages: list[tuple[str, str]]) -> BaseModel:
        system, turns = _to_converse(messages)
        kwargs: dict[str, Any] = {
            "modelId": self._model_id,
            "messages": turns,
            "inferenceConfig": {"maxTokens": self._max_tokens},
            "toolConfig": {
                "tools": [{
                    "toolSpec": {
                        "name": self._tool_name,
                        "description": self._tool_description,
                        "inputSchema": {"json": self._schema},
                    }
                }],
                "toolChoice": {"tool": {"name": self._tool_name}},
            },
        }
        if system:
            kwargs["system"] = system

        response = self._client.converse(**kwargs)
        content = response["output"]["message"]["content"]
        for block in content:
            tool_use = block.get("toolUse")
            if tool_use and tool_use.get("name") == self._tool_name:
                return self._model.model_validate(tool_use["input"])
        raise ValueError(f"Bedrock returned no '{self._tool_name}' tool use: {content!r}")

    def warmup(self) -> bool:
        """Best-effort warm invocation to defeat cold starts. Never raises."""
        try:
            self.invoke([("system", "warmup"), ("human", "ping")])
            return True
        except Exception as e:  # noqa: BLE001 — warmup is best-effort
            logger.warning("bedrock_warmup_failed", model_id=self._model_id, error=str(e))
            return False
