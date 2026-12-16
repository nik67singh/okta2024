"""Prefix Bedrock RAG auto-create names with LITELLM_KB_ENV.

Upstream ``bedrock_ingestion.py`` hardcodes ``litellm-kb-{8hex}`` (S3, AOSS)
and ``litellm-bedrock-kb-{8hex}`` (IAM role). Dest-dev and dest-uat share an
AWS account, so a bare ``litellm-kb-*`` IAM grant cannot isolate environments.
There is no upstream setting for a bucket-name prefix.

With ``LITELLM_KB_ENV=dev`` auto-create becomes ``litellm-kb-dev-{8hex}``,
which matches SRE's ``litellm-kb-dev-*`` grant. UAT later is the same patch
plus ``LITELLM_KB_ENV=uat``. ``s3_prefix`` is an object-key prefix, not this.

Skip wrapping when the env is unset or invalid so a missing overlay degrades
to upstream names instead of CrashLooping. Drop when upstream accepts a
resource-name prefix.
"""

import functools
import inspect
import os
import re

from _patchlib import log

_MARKER = "_okta_kb_env_name_patch"
_ENV_RE = re.compile(r"^[a-z][a-z0-9]{0,11}$")
_AUTO_KB_RE = re.compile(r"^litellm-kb-([0-9a-f]{8})$")
_applied = False


def kb_env():
    raw = os.environ.get("LITELLM_KB_ENV", "").strip().lower()
    if not raw:
        return ""
    if not _ENV_RE.fullmatch(raw):
        log(f"LITELLM_KB_ENV={raw!r} is not a safe S3 name token; leaving upstream names")
        return ""
    return raw


def qualify_unique_id(unique_id):
    env = kb_env()
    if not env or not isinstance(unique_id, str) or not unique_id:
        return unique_id
    prefix = f"{env}-"
    if unique_id.startswith(prefix):
        return unique_id
    return prefix + unique_id


def qualify_auto_kb_name(kb_name):
    env = kb_env()
    if not env or not isinstance(kb_name, str):
        return kb_name
    already = f"litellm-kb-{env}-"
    if kb_name.startswith(already):
        return kb_name
    match = _AUTO_KB_RE.fullmatch(kb_name)
    if match is None:
        return kb_name
    return f"litellm-kb-{env}-{match.group(1)}"


def _wrap_first_str_arg(original, qualifier):
    if getattr(original, _MARKER, False):
        return original

    if inspect.iscoroutinefunction(original):

        @functools.wraps(original)
        async def wrapped(self, *args, **kwargs):
            args, kwargs = _qualify_args(args, kwargs, qualifier)
            return await original(self, *args, **kwargs)

    else:

        @functools.wraps(original)
        def wrapped(self, *args, **kwargs):
            args, kwargs = _qualify_args(args, kwargs, qualifier)
            return original(self, *args, **kwargs)

    setattr(wrapped, _MARKER, True)
    return wrapped


def _qualify_args(args, kwargs, qualifier):
    if args:
        return (qualifier(args[0]),) + args[1:], kwargs
    for key in ("unique_id", "kb_name"):
        if key in kwargs:
            kwargs = dict(kwargs)
            kwargs[key] = qualifier(kwargs[key])
            break
    return args, kwargs


def apply():
    global _applied
    if _applied:
        return

    env = kb_env()
    if not env:
        log("LITELLM_KB_ENV unset; leaving upstream litellm-kb-{8hex} names")
        _applied = True
        return

    try:
        from litellm.rag.ingestion.bedrock_ingestion import BedrockRAGIngestion
    except Exception as exc:
        log(f"Could not import BedrockRAGIngestion: {exc}")
        return

    unique_id_methods = (
        "_create_s3_bucket",
        "_create_opensearch_collection",
        "_create_bedrock_role",
    )
    kb_name_methods = (
        "_create_knowledge_base",
        "_create_data_source",
    )
    missing = [
        name
        for name in unique_id_methods + kb_name_methods
        if getattr(BedrockRAGIngestion, name, None) is None
    ]
    if missing:
        log(f"BedrockRAGIngestion missing {missing}; skipping KB env name patch")
        return

    for name in unique_id_methods:
        original = getattr(BedrockRAGIngestion, name)
        setattr(BedrockRAGIngestion, name, _wrap_first_str_arg(original, qualify_unique_id))
    for name in kb_name_methods:
        original = getattr(BedrockRAGIngestion, name)
        setattr(BedrockRAGIngestion, name, _wrap_first_str_arg(original, qualify_auto_kb_name))

    _applied = True
    log(f"Installed Bedrock RAG resource-name prefix LITELLM_KB_ENV={env}")
