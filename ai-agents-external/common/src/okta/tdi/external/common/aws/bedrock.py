import asyncio
import random
from functools import lru_cache
from typing import Literal

import botocore.config
from botocore.retries.standard import StandardRetryConditions, RetryEventAdapter, RetryContext

from okta.tdi.external.common.aws.client import aws_client
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import logger, safe_clip, safe_len

log = logger(__name__)


@lru_cache(maxsize=1)
def bedrock():
    return aws_client("bedrock", region_name=Env.current().aws_region)


@lru_cache(maxsize=5)
def bedrock_runtime(connect_timeout=10, read_timeout=60, max_retries=3, max_wait_seconds=3):
    """
    Below does configure client to avoid of using boto3 ExponentialBackoff retry.
    Note: ExponentialBackoff has max 20 secs (can't be overridden), see package botocore/retries/standard.py
    So the retry sequence is 1s, 2s, 4s, 8s, 16s, 20s, 20s, 20s... multiplied by random ~ uniform[0, 1].
    The exponential backoff works well if a remote service experiences downtime, but for bedrock scenario,
    the problem is not with the service but some occasional network transient errors that can be resolved with much faster retries,
    so we could avoid running into the longer tail of the exponential backoff and retry faster by having just jitter without backoff.

    Note 1: cache maxsize > 1 to accommodate different timeout, retry and other settings.
    Note 2: all timeouts are in seconds
    """

    clipped_connect_timeout = safe_clip(connect_timeout, lower=0)
    clipped_read_timeout = safe_clip(read_timeout, lower=0)
    clipped_max_retries = safe_clip(max_retries, lower=1)

    min_wait_seconds = 0.1
    clipped_max_wait_seconds = safe_clip(max_wait_seconds, lower=min_wait_seconds)

    log.info(f"Bedrock Runtime config: "
             f"connect_timeout={clipped_connect_timeout}s, "
             f"read_timeout={clipped_read_timeout}s, "
             f"max_retries={clipped_max_retries}, "
             f"max_wait={clipped_max_wait_seconds}s")

    # these botocore retry utilities are crucial as those help to detect a retryable event based
    # on status code, exception type (timeout, throttling, quota exceeded, etc.), those also used by
    # standard retry boto3 handlers, and we are re-using them to not duplicate the logic of detecting retryable events
    retry_adapter = RetryEventAdapter()
    retry_conditions = StandardRetryConditions(max_attempts=clipped_max_retries)  # positive if 1-based attempt < max_retries

    def handle_retry(**kwargs):
        context: RetryContext = retry_adapter.create_retry_context(**kwargs)
        if not retry_conditions.is_retryable(context):
            return None  # non retryable event or max attempts reached
        # will use bounded jitter without backoff
        t = min_wait_seconds + random.random() * (clipped_max_wait_seconds - min_wait_seconds)
        log.warning(f"Bedrock Runtime retry attempt {context.attempt_number}/{clipped_max_retries}, "
                    f"waiting for {t:.2f} seconds, "
                    f"cause: {context.caught_exception}")
        return t

    config = botocore.config.Config(connect_timeout=clipped_connect_timeout, read_timeout=clipped_read_timeout)
    client = aws_client("bedrock-runtime", region_name=Env.current().aws_region, config=config)
    client.meta.events.register("needs-retry.*", handle_retry)
    return client


@lru_cache(maxsize=1)
def bedrock_agent():
    """
    Bedrock Agent client for managing knowledge bases and data sources.
    Used for operations like starting ingestion jobs, syncing data sources, etc.
    """
    return aws_client("bedrock-agent", region_name=Env.current().aws_region)


@lru_cache(maxsize=1)
def bedrock_agent_runtime():
    return aws_client("bedrock-agent-runtime", region_name=Env.current().aws_region)


async def apply_guardrail(text: str, is_input=False, mask_policy: Literal["bedrock", "alias", "full"] = "alias") -> dict:
    guardrail_id = Env.current().bedrock_guardrail_id
    guardrail_version = Env.current().bedrock_guardrail_version
    if safe_len(text) == 0:
        return {"text": text, "is_blocked": False}
    if safe_len(guardrail_id) == 0:
        log.warning("Bedrock Guardrail is disabled, missing guardrail id")
        return {"text": text, "is_blocked": False}

    response = await asyncio.to_thread(
        bedrock_runtime(read_timeout=5).apply_guardrail,
        guardrailIdentifier=guardrail_id,
        guardrailVersion=guardrail_version,
        source="INPUT" if is_input else "OUTPUT",
        content=[{"text": {"text": text}}],
        outputScope="INTERVENTIONS"
    )

    # if there is at least one BLOCKED action must return False
    # for PII there is intervention, but it should be masked, not blocked
    if response.get("action") != "GUARDRAIL_INTERVENED":
        return {"text": text, "is_blocked": False}

    guarded_text = response.get("outputs", [{"text": text}])[0].get("text", text) if mask_policy == "bedrock" else text
    for assessment in response.get("assessments", []):
        # see: https://docs.aws.amazon.com/boto3/latest/reference/services/bedrock-runtime/client/apply_guardrail.html
        for cat, subcat in [("topicPolicy", "topics"), ("contentPolicy", "filters"),
                            ("wordPolicy", "customWords"), ("wordPolicy", "managedWordLists"),
                            ("sensitiveInformationPolicy", "piiEntities"), ("sensitiveInformationPolicy", "regexes")]:
            for it in assessment.get(cat, {}).get(subcat, []):
                if it.get("action") == "BLOCKED":
                    log.warning(f"Bedrock Guardrail has intervened with BLOCKED action due to {cat}.{subcat}, assessment {it}, use following text to troubleshoot: '{text}'")
                    return {"is_blocked": True}

        if mask_policy in ["alias", "full"]: # will use custom masking policy
            for cat, subcat in [("sensitiveInformationPolicy", "piiEntities"), ("sensitiveInformationPolicy", "regexes")]:
                for it in assessment.get(cat, {}).get(subcat, []):
                    if it.get("action") == "ANONYMIZED":
                        match = it["match"]
                        pii_type = it.get("type")
                        if mask_policy == "alias":
                            guarded_text = guarded_text.replace(match, f"[{pii_type.lower()}]")
                        else:  # full
                            guarded_text = guarded_text.replace(match, Env.current().pii_full_mask)

    return {
        "is_blocked": False,
        "text": guarded_text
    }
