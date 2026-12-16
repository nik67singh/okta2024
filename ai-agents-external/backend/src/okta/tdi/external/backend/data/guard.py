import os
import os.path
import re
from functools import lru_cache
from typing import AsyncIterator, Literal
import asyncio

from langchain_core.messages import AIMessageChunk
from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig

from okta.tdi.external.common.aws.bedrock import apply_guardrail
from okta.tdi.external.common.aws.s3 import s3_download_unzip, bucket_and_key
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import logger, check_true

log = logger(__name__)
__PII_LOCK = asyncio.Lock()

PRESIDIO_ENTITIES = ["PERSON", "PHONE_NUMBER", "EMAIL_ADDRESS"]
CUSTOM_ENTITIES = ["ORG_ID", "SKU_ID", "IP_ADDRESS", "TOKEN"]


# the rest will be covered by Bedrock Guardrails, but can be also added here for redundancy
INPUT_ENTITIES = ["TOKEN"]
OUTPUT_ENTITIES = ["TOKEN"]


CUSTOM_ENTITY_CONFIG = {
    "ORG_ID": {
        "direction": "in",
        "pattern_env": "ORG_PATTERN",
        "default_pattern": r'org_id\s*:\s*([^",\s]+)',
        "entity_env": "ORG_ENTITY_NAME",
        "default_entity": "ORG_ID",
        "replacement_env": "ORG_VALUE_TO_REPLACE",
        "default_replacement": "[REDACTED]",
    },
    "IP_ADDRESS": {
        "direction": "in",
        "pattern_env": "IP_ADDRESS_PATTERN",
        "default_pattern": r'\b(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(\.(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}\b',
        "entity_env": "IP_ADDRESS_ENTITY_NAME",
        "default_entity": "IP_ADDRESS",
        "replacement_env": "IP_ADDRESS_VALUE_TO_REPLACE",
        "default_replacement": "[REDACTED]",
    },
    "TOKEN": {
        "direction": "in",
        "pattern_env": "TOKEN_PATTERN",
        "default_pattern": r'(eyJ[A-Za-z0-9-_=]+\.[A-Za-z0-9-_=]+\.?[A-Za-z0-9-_.+/=]*)|([a-fA-F0-9]{32,})|((sk|pk)_[a-zA-Z0-9]{20,})',
        "entity_env": "TOKEN_ENTITY_NAME",
        "default_entity": "TOKEN",
        "replacement_env": "TOKEN_VALUE_TO_REPLACE",
        "default_replacement": "[REDACTED]",
    },
}

def init_pii_engine():
    s3_url = f"s3://{Env.current().app_bucket}/models/{Env.current().spacy_model}.zip"
    log.info(f"Downloading spaCy model from: {s3_url}")
    bucket, key = bucket_and_key(s3_url)
    spacy_home = os.getenv("SPACY_HOME")
    s3_download_unzip(path=spacy_home, bucket=bucket, key=key)
    check_true(os.path.isdir(spacy_home), f"Directory {spacy_home} does not exist")
    log.info("Loading spaCy NLP engine into memory")
    analyzer_engine()
    log.info("spaCy NLP engine ready")


@lru_cache(maxsize=1)
def analyzer_engine() -> AnalyzerEngine:
    spacy_home = os.getenv("SPACY_HOME")
    spacy_model = os.getenv("SPACY_MODEL")
    model_path = os.path.join(spacy_home, spacy_model) if spacy_home and spacy_model else None

    if model_path and os.path.isdir(model_path):
        log.info(f"Loading spaCy model from: {model_path}")
        configuration = {
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": model_path}],
        }
    else:
        log.info("Loading spaCy model from default install (en_core_web_md)")
        configuration = {
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": "en_core_web_md"}],
        }

    nlp_engine = NlpEngineProvider(nlp_configuration=configuration).create_engine()
    return AnalyzerEngine(nlp_engine=nlp_engine)

@lru_cache(maxsize=1)
def anonymizer_engine() -> AnonymizerEngine:
    return AnonymizerEngine()

@lru_cache(maxsize=1)
def custom_recognizers() -> tuple[PatternRecognizer, ...]:
    return tuple(
        PatternRecognizer(
            supported_entity=entity,
            patterns=[Pattern(name=entity, regex=config["default_pattern"], score=float(Env.current().pii_recognizer_score or "1.0"))],
        )
        for entity, config in CUSTOM_ENTITY_CONFIG.items()
    )

async def mask_pii(text: str,
                   direction: Literal["in", "out"] = "in",
                   extra_allow: list[str] | None = None,
                   mask_policy: Literal["alias", "full"] = "alias") -> str:
    async with __PII_LOCK:
        return await asyncio.to_thread(blocking_mask_pii, text, direction, extra_allow, mask_policy)

_REDACTED = "[REDACTED]"
_OPERATORS = {entity: OperatorConfig("replace", {"new_value": _REDACTED}) for entity in PRESIDIO_ENTITIES}


def _allow_list(extra: list[str] | None = None) -> list[str] | None:
    raw = Env.current().pii_allow_list
    base = [s.strip() for s in raw.split(",") if s.strip()] if raw else []
    combined = base + [s for s in (extra or []) if s]
    return combined if combined else None


def blocking_mask_pii(text: str,
                      direction: Literal["in", "out"] = "in",
                      extra_allow: list[str] | None = None,
                      mask_policy: Literal["alias", "full"] = "alias") -> str:
    entities = INPUT_ENTITIES if direction == "in" else OUTPUT_ENTITIES
    results = analyzer_engine().analyze(
        text=text, entities=entities, language="en",
        allow_list=_allow_list(extra_allow),
        ad_hoc_recognizers=list(custom_recognizers())
    )
    mask_operator = {
        entity: OperatorConfig("replace", {"new_value": Env.current().pii_full_mask}) for entity in entities
    } if mask_policy == "full" else {
        entity: OperatorConfig("replace", {"new_value": f"[{entity.lower()}]"}) for entity in entities
    }
    return anonymizer_engine().anonymize(text=text, analyzer_results=results, operators=mask_operator).text

def _chunk_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            item["text"] for item in content
            if isinstance(item, dict) and item.get("type") == "text" and item.get("text")
        )
    return ""


def sanitize_content(text: str) -> str:
    # some security topics SSO, SAML, MFA if written in lowercase can be misinterpreted by guardrails and associated with denied topics,
    # so we can apply some basic sanitization to mitigate false positives while still preserving the meaning of the input for intent detection and response generation.
    res = re.sub(r"\b(ss+o+|s+a+m+l+|m+f+a+)\b", lambda m: m.group(1).upper(), text)
    return res


async def apply_sanitized_guardrail(text: str, is_input: bool = False) -> dict:
    return await apply_guardrail(sanitize_content(text), is_input=is_input)


async def pii_guarded_stream(stream: AsyncIterator[AIMessageChunk], buffer_size: int = 64, extra_allow: list[str] | None = None) -> AsyncIterator[AIMessageChunk]:
    if Env.current().guardrails_enabled != "true":
        async for chunk in stream:
            yield chunk
        return
    buffer: list[str] = []
    total = 0
    chunk_count = 0
    yield_count = 0
    async for chunk in stream:
        chunk_count += 1
        is_last = chunk.chunk_position == "last"
        text = _chunk_text(chunk.content)
        if text:
            buffer.append(text)
            total += len(text)
        at_boundary = text.endswith(("\n", ".", "!", "?"))
        if is_last or (total >= buffer_size and at_boundary):
            flushed = "".join(buffer)
            buffer.clear()
            total = 0
            yield_count += 1
            guarded = await apply_sanitized_guardrail(flushed, is_input=False)
            if guarded["is_blocked"]:
                log.warning(f"Guardrail blocked output with content: '{flushed}'")
                yield AIMessageChunk(content="", chunk_position="last" if is_last else None)
            else:
                masked = await mask_pii(guarded["text"], direction="out", extra_allow=extra_allow) if flushed else ""
                yield AIMessageChunk(content=masked, chunk_position="last" if is_last else None)
    if buffer:
        flushed = "".join(buffer)
        yield_count += 1
        guarded = await apply_sanitized_guardrail(flushed, is_input=False)
        if guarded["is_blocked"]:
            log.warning(f"Guardrail blocked output with content: '{flushed}'")
            yield AIMessageChunk(content="", chunk_position="last")
        else:
            masked = await mask_pii(guarded["text"], direction="out", extra_allow=extra_allow)
            yield AIMessageChunk(content=masked, chunk_position="last")
