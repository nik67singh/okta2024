"""Shared Bedrock model helpers for OpenEvals tests."""

from __future__ import annotations

from typing import Any, Callable

from langchain_aws import BedrockEmbeddings, ChatBedrock, ChatBedrockConverse


ConfigResolver = Callable[..., Any]


def create_bedrock_chat_llm(
    model_id: str,
    region_name: str,
    temperature: float = 0,
) -> ChatBedrock:
    """Create a Bedrock chat LLM with consistent defaults."""
    import os
    kwargs: dict[str, Any] = {
        "model_id": model_id,
        "region_name": region_name,
        "model_kwargs": {"temperature": temperature},
    }
    # When explicit session credentials are available (CI/CD, manual export),
    # remove AWS_PROFILE temporarily so ChatBedrock doesn't try to resolve
    # a named profile that may not exist on this machine.
    if os.getenv("AWS_ACCESS_KEY_ID") and os.getenv("AWS_SECRET_ACCESS_KEY"):
        saved_profile = os.environ.pop("AWS_PROFILE", None)
        try:
            llm = ChatBedrock(**kwargs)
        finally:
            if saved_profile is not None:
                os.environ["AWS_PROFILE"] = saved_profile
        return llm
    return ChatBedrock(**kwargs)


def create_bedrock_converse_llm(
    model_id: str,
    region_name: str,
    temperature: float = 0,
    max_tokens: int = 1024,
) -> ChatBedrockConverse:
    """Create a Bedrock Converse LLM with structured-output support.

    ``ChatBedrockConverse`` (unlike ``ChatBedrock``) exposes
    ``with_structured_output()`` which is required for the G-Eval
    chain-of-thought pattern with Pydantic schemas.
    """
    import os
    import boto3

    client = boto3.client("bedrock-runtime", region_name=region_name)
    kwargs: dict[str, Any] = {
        "client": client,
        "model": model_id,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if os.getenv("AWS_ACCESS_KEY_ID") and os.getenv("AWS_SECRET_ACCESS_KEY"):
        saved_profile = os.environ.pop("AWS_PROFILE", None)
        try:
            llm = ChatBedrockConverse(**kwargs)
        finally:
            if saved_profile is not None:
                os.environ["AWS_PROFILE"] = saved_profile
        return llm
    return ChatBedrockConverse(**kwargs)


def create_bedrock_converse_judge_llm(
    get_test_config: ConfigResolver,
    model_id: str | None = None,
    temperature: float = 0,
    max_tokens: int = 1024,
) -> ChatBedrockConverse:
    """Create a Bedrock Converse judge model resolved from test config."""
    cfg = get_test_config()
    return create_bedrock_converse_llm(
        model_id=model_id or cfg.bedrock_model_id,
        region_name=cfg.aws_region,
        temperature=temperature,
        max_tokens=max_tokens,
    )


def create_bedrock_judge_llm(
    get_test_config: ConfigResolver,
    model_id: str | None = None,
    temperature: float = 0,
) -> ChatBedrock:
    """Create a Bedrock judge model resolved from test config."""
    cfg = get_test_config()
    return create_bedrock_chat_llm(
        model_id=model_id or cfg.bedrock_model_id,
        region_name=cfg.aws_region,
        temperature=temperature,
    )


def create_bedrock_embeddings(
    get_test_config: ConfigResolver,
    model_id: str = "amazon.titan-embed-text-v1",
) -> BedrockEmbeddings:
    """Create Bedrock embeddings model resolved from test config region."""
    import os
    cfg = get_test_config()
    kwargs: dict[str, Any] = {
        "model_id": model_id,
        "region_name": cfg.aws_region,
    }
    if os.getenv("AWS_ACCESS_KEY_ID") and os.getenv("AWS_SECRET_ACCESS_KEY"):
        saved_profile = os.environ.pop("AWS_PROFILE", None)
        try:
            emb = BedrockEmbeddings(**kwargs)
        finally:
            if saved_profile is not None:
                os.environ["AWS_PROFILE"] = saved_profile
        return emb
    return BedrockEmbeddings(**kwargs)
