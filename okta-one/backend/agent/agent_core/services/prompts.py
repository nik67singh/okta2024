"""
Prompt Service - Fetch system prompts from LangSmith Hub by name.

Responsibilities:
  - Fetch prompts from LangSmith Hub using prompt_name from skill config
  - Fetch chains (prompt + model) from LangSmith with include_model=True
  - Extract the LLM model from a LangSmith chain for use as primary LLM
  - Cache fetched prompts and chains to avoid repeated API calls
  - Fall back to a default prompt if LangSmith is unavailable
  - Support prompt versioning (latest by default, specific version if needed)

Used by: load_skill node (via SkillLoader)
"""
import os
from observability import get_logger, emit_metric
import asyncio
from typing import Any, Optional

from langsmith import Client

from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.core.prompt_config import PromptConfig
from agent_core.utils.cache import LRUCache
from agent_core.utils.env import env_bool

logger = get_logger(__name__)

# Imported from PromptConfig — edit in src/core/prompt_config.py
DEFAULT_SYSTEM_PROMPT = PromptConfig.DEFAULT_SYSTEM_PROMPT

# Sentinel stored in cache for prompts that don't exist in LangSmith (404 / empty).
# Distinguishable from None (cache miss) so repeated calls return immediately
# without hitting the LangSmith API again.
_MISS = object()

def _is_trusted_langsmith_endpoint(endpoint: str) -> bool:
    """Return True only when ``endpoint`` points at a known self-hosted LangSmith.

    Used to gate ``dangerously_pull_public_prompt`` on the four ``pull_prompt``
    / ``pull_prompt_commit`` call sites below. The SDK's safety guard exists
    to prevent silent deserialisation of untrusted code embedded in prompts
    authored by strangers on cloud LangSmith's public hub. We only bypass it
    when we know the endpoint serves an internally-deployed, internally-
    authored instance — anything else (cloud, an unknown proxy, an empty
    value) keeps the guard active and lets the SDK refuse the pull, which
    falls through to ``DEFAULT_SYSTEM_PROMPT`` via the existing exception
    handlers.

    The allowlist is hostname-only, derived from the URL — query strings,
    paths, and ports are ignored.
    """
    if not endpoint:
        return False
    from urllib.parse import urlparse
    try:
        host = (urlparse(endpoint).hostname or "").lower()
    except Exception:
        return False
    if not host:
        return False
    # Cluster-local Kubernetes Service DNS — what every workload pod uses
    # in the platform's standard self-hosted deployment.
    if host == "langsmith-backend.langchain.svc.cluster.local":
        return True
    # Internal-only ingress subdomains for the same deployment, in case a
    # caller is pointed at the Istio gateway path instead of the in-cluster
    # service DNS for diagnostic reasons.
    if host.startswith("langsmith.") and host.endswith(".atko.ai"):
        return True
    # Internal ELB hostnames for the self-hosted LangSmith deployment —
    # used when calling the endpoint directly (e.g. local dev outside the cluster).
    if host.endswith(".elb.us-west-2.amazonaws.com"):
        return True
    return False


# Computed once at import. Re-import the module if ``LANGSMITH_ENDPOINT``
# changes at runtime. Surfaced as a module constant so it's grep-able and
# the gating decision is obvious during code review.
# LANGSMITH_TRUST_ENDPOINT=1 lets local-dev setups bypass the hostname
# allowlist when LANGSMITH_ENDPOINT is a known-good internal endpoint that
# doesn't match the cluster-DNS or *.atko.ai patterns.
_TRUST_PUBLIC_PROMPT_PULL = (
    env_bool("LANGSMITH_TRUST_ENDPOINT", False)
    or _is_trusted_langsmith_endpoint(os.getenv("LANGSMITH_ENDPOINT", ""))
)

# Workspace owner used to qualify bare prompt names for self-hosted LangSmith.
# Self-hosted instances don't resolve the SDK's "-" placeholder to the API
# key's home workspace the way cloud LangSmith does — an explicit owner is
# required. Set to the workspace UUID visible in the LangSmith UI URL:
#   https://<your-langsmith-host>/o/<uuid>/...
# Leave empty to pass bare names (only works on cloud LangSmith).
LANGSMITH_PROMPT_OWNER = os.getenv("LANGSMITH_PROMPT_OWNER", "default")


def _qualify_prompt_name(prompt_name: str) -> str:
    """Prefix bare prompt names with LANGSMITH_PROMPT_OWNER.

    No-op when the name already contains an owner (owner/name), when a
    commit suffix is present (owner/name:commit), or when
    LANGSMITH_PROMPT_OWNER is empty.
    """
    if not LANGSMITH_PROMPT_OWNER:
        return prompt_name
    head = prompt_name.split(":", 1)[0]
    if "/" in head:
        return prompt_name
    return f"{LANGSMITH_PROMPT_OWNER}/{prompt_name}"


class PromptService:
    """Fetch and cache system prompts and chains from LangSmith Hub."""

    def __init__(self, cache_ttl: int = 60):
        langsmith_endpoint = os.getenv("LANGSMITH_ENDPOINT")
        if langsmith_endpoint:
            self.client = Client(api_url=langsmith_endpoint)
        else:
            self.client = Client()

        self._cache = LRUCache(max_size=100, ttl=cache_ttl)
        self._chain_cache = LRUCache(max_size=50, ttl=cache_ttl)
        logger.info(f"PromptService initialized (cache_ttl={cache_ttl}s)")

    # ── Prompt text only ──────────────────────────────────────────────────

    async def get_prompt(self, prompt_name: str) -> str:
        """
        Fetch a prompt from LangSmith Hub by name.
        Returns cached version if available.
        Falls back to DEFAULT_SYSTEM_PROMPT if LangSmith fetch fails.
        """
        # Check cache
        cached = self._cache.get(prompt_name)
        if cached is _MISS:
            return DEFAULT_SYSTEM_PROMPT
        if cached is not None:
            logger.debug(f"Using cached prompt: {prompt_name}")
            return cached

        try:
            prompt_obj = await asyncio.to_thread(
                self.client.pull_prompt,
                _qualify_prompt_name(prompt_name),
                dangerously_pull_public_prompt=_TRUST_PUBLIC_PROMPT_PULL,
            )
            prompt_text = self._extract_prompt_text(prompt_obj)

            if prompt_text:
                self._cache.set(prompt_name, prompt_text)
                logger.info(f"Pulled prompt from LangSmith: {prompt_name} ({len(prompt_text)} chars)")
                return prompt_text
            else:
                logger.warning(f"Empty prompt from LangSmith: {prompt_name}, using default")
                return DEFAULT_SYSTEM_PROMPT

        except Exception as e:
            logger.exception("LangSmith prompt pull failed",
                         prompt_name=prompt_name,
                         **error_log_fields(e, default_code=ErrorCode.PROMPT_FETCH_FAILED))
            emit_metric("LangSmithPromptFailure", 1, unit="Count", dimensions={"prompt_name": prompt_name})
            return DEFAULT_SYSTEM_PROMPT

    async def get_prompt_optional(self, prompt_name: str) -> Optional[str]:
        """
        Fetch a prompt from LangSmith Hub by name without a default fallback.
        Returns None on error or empty result so the caller can decide what to do.
        """
        if not prompt_name:
            return None
        cached = self._cache.get(prompt_name)
        if cached is _MISS:
            return None
        if cached is not None:
            logger.debug(f"Using cached prompt: {prompt_name}")
            return cached

        try:
            prompt_obj = await asyncio.to_thread(
                self.client.pull_prompt,
                _qualify_prompt_name(prompt_name),
                dangerously_pull_public_prompt=_TRUST_PUBLIC_PROMPT_PULL,
            )
            prompt_text = self._extract_prompt_text(prompt_obj)

            if prompt_text:
                self._cache.set(prompt_name, prompt_text)
                logger.info(f"Pulled prompt from LangSmith: {prompt_name} ({len(prompt_text)} chars)")
                return prompt_text

            logger.warning(f"Empty prompt from LangSmith: {prompt_name}")
            self._cache.set(prompt_name, _MISS)
            return None

        except Exception as e:
            logger.exception("LangSmith prompt pull failed",
                         prompt_name=prompt_name,
                         **error_log_fields(e, default_code=ErrorCode.PROMPT_FETCH_FAILED))
            emit_metric("LangSmithPromptFailure", 1, unit="Count", dimensions={"prompt_name": prompt_name})
            self._cache.set(prompt_name, _MISS)
            return None

    # ── Chain with model (prompt | model) ─────────────────────────────────

    async def pull_chain_with_model(self, prompt_name: str) -> Optional[Any]:
        """
        Pull a chain (prompt + model) from LangSmith Hub.

        This is the PRIMARY way to get both prompt and model configuration.
        The returned chain is a RunnableSequence (prompt | model) that can be
        invoked directly or decomposed to extract the model.

        Args:
            prompt_name: Name of the prompt in LangSmith Hub.

        Returns:
            Runnable chain (prompt | model) or None if not found.
        """
        cached = self._chain_cache.get(prompt_name)
        if cached is not None:
            logger.debug(f"Using cached chain: {prompt_name}")
            return cached

        try:
            chain = await asyncio.to_thread(
                self._pull_chain_permissive,
                prompt_name,
            )

            if chain:
                self._chain_cache.set(prompt_name, chain)
                logger.info(f"Pulled chain with model from LangSmith: {prompt_name}")
                return chain
            else:
                logger.warning(f"Empty chain returned from LangSmith: {prompt_name}")
                return None

        except Exception as e:
            logger.exception("LangSmith chain pull failed",
                         prompt_name=prompt_name,
                         **error_log_fields(e, default_code=ErrorCode.PROMPT_FETCH_FAILED))
            emit_metric("LangSmithPromptFailure", 1, unit="Count", dimensions={"prompt_name": prompt_name})
            return None

    def _pull_chain_permissive(self, prompt_name: str):
        """
        Pull a chain (prompt + model) from LangSmith, allowing partner integrations
        (e.g. ChatBedrockConverse from langchain_aws) to be deserialized.
        """
        import sys
        import importlib

        # Fetch the raw manifest so we can inspect it before loading.
        prompt_commit = self.client.pull_prompt_commit(
            _qualify_prompt_name(prompt_name),
            include_model=True,
            dangerously_pull_public_prompt=_TRUST_PUBLIC_PROMPT_PULL,
        )
        manifest = prompt_commit.manifest

        # Discover partner class paths embedded in the manifest and build
        # identity mappings so langchain_core knows how to import them.
        partner_mappings: dict[tuple, tuple] = {}
        self._collect_partner_class_paths(manifest, partner_mappings)

        # Resolve the real load function from the submodule (not the package
        # __init__ attribute, which langsmith never touches).
        if "langchain_core.load.load" not in sys.modules:
            importlib.import_module("langchain_core.load.load")
        load_fn = sys.modules["langchain_core.load.load"].load

        return load_fn(
            manifest,
            additional_import_mappings=partner_mappings or None,
            allowed_objects="all",
        )

    @staticmethod
    def _collect_partner_class_paths(
        obj: Any, mappings: dict, _seen: Optional[set] = None
    ) -> None:
        """Recursively scan a LangSmith manifest for unregistered partner class paths.

        For every `{"lc": 1, "type": "constructor", "id": [...]}` entry whose
        root namespace is not `langchain_core` AND whose path is not already a
        key in `ALL_SERIALIZABLE_MAPPINGS`, an identity entry is added to
        *mappings*.  This tells langchain_core's Reviver to allow the class and
        to import it directly from its namespace.

        Paths that are already in `ALL_SERIALIZABLE_MAPPINGS` are intentionally
        skipped: they already have a correct remapping (e.g.
        `langchain.prompts.chat.ChatPromptTemplate` →
        `langchain_core.prompts.chat.ChatPromptTemplate`) that must not be
        overridden with an identity self-mapping.
        """
        import sys

        if _seen is None:
            _seen = set()
        obj_id = id(obj)
        if obj_id in _seen:
            return
        _seen.add(obj_id)

        lc_module = sys.modules.get("langchain_core.load.load")
        existing_keys: set = (
            set(lc_module.ALL_SERIALIZABLE_MAPPINGS.keys()) if lc_module else set()
        )

        if isinstance(obj, dict):
            if (
                obj.get("lc") == 1
                and obj.get("type") == "constructor"
                and isinstance(obj.get("id"), list)
                and obj["id"]
                and obj["id"][0] != "langchain_core"
            ):
                path = tuple(obj["id"])
                if path not in existing_keys:
                    mappings[path] = path
            for v in obj.values():
                PromptService._collect_partner_class_paths(v, mappings, _seen)
        elif isinstance(obj, list):
            for item in obj:
                PromptService._collect_partner_class_paths(item, mappings, _seen)

    @staticmethod
    def extract_model_from_chain(chain) -> Optional[Any]:
        """
        Extract the LLM model from a LangSmith chain (RunnableSequence).

        LangSmith chains are structured as: prompt | model
        The model is the last step in the sequence.

        Args:
            chain: A RunnableSequence returned by pull_prompt(include_model=True).

        Returns:
            The LLM model object (e.g. ChatOpenAI, ChatBedrockConverse) or None.
        """
        if chain is None:
            return None

        try:
            # RunnableSequence exposes .last for the final step
            if hasattr(chain, "last"):
                model = chain.last
                logger.info(f"Extracted model from chain: {type(model).__name__}")
                return model

            # Fallback: try .steps[-1]
            if hasattr(chain, "steps") and chain.steps:
                model = chain.steps[-1]
                logger.info(f"Extracted model from chain steps: {type(model).__name__}")
                return model

        except Exception as e:
            logger.warning(f"Failed to extract model from chain: {e}")

        return None

    @staticmethod
    def extract_prompt_from_chain(chain) -> Optional[str]:
        """
        Extract the prompt text from a LangSmith chain (RunnableSequence).

        Args:
            chain: A RunnableSequence returned by pull_prompt(include_model=True).

        Returns:
            The prompt text string or None.
        """
        if chain is None:
            return None

        try:
            # RunnableSequence: first step is typically the prompt template
            prompt_template = None
            if hasattr(chain, "first"):
                prompt_template = chain.first
            elif hasattr(chain, "steps") and chain.steps:
                prompt_template = chain.steps[0]

            if prompt_template is None:
                return None

            # Extract text from ChatPromptTemplate
            if hasattr(prompt_template, "messages"):
                for message in prompt_template.messages:
                    if hasattr(message, "prompt") and hasattr(message.prompt, "template"):
                        return message.prompt.template
                    elif hasattr(message, "content"):
                        return message.content

            if hasattr(prompt_template, "template"):
                return prompt_template.template

        except Exception as e:
            logger.warning(f"Failed to extract prompt from chain: {e}")

        return None

    # ── Prompt naming (matches react_agent LangSmithPromptService) ─────────

    @staticmethod
    def _sanitize_prompt_name(name: str) -> str:
        """Sanitize a name to a valid LangSmith prompt slug.

        Mirrors react_agent's LangSmithPromptService._sanitize_prompt_name().
        """
        sanitized = name.lower().strip()
        sanitized = "".join(c if c.isalnum() or c == "-" else "-" for c in sanitized)
        while "--" in sanitized:
            sanitized = sanitized.replace("--", "-")
        sanitized = sanitized.strip("-")
        return sanitized or "unnamed"

    @classmethod
    def get_prompt_name(cls, agent_name: str, prompt_type: str = "system") -> str:
        """Derive LangSmith prompt name from agent name.

        Examples:
            get_prompt_name("IT Support Agent") → "it-support-agent-system-prompt"
        """
        return f"{cls._sanitize_prompt_name(agent_name)}-{prompt_type}-prompt"

    @classmethod
    def get_mcp_prompt_name(cls, mcp_name: str) -> str:
        """Derive LangSmith prompt name for a shared MCP server.

        MCP prompts are shared across agents.
        Examples:
            get_mcp_prompt_name("Kendra MCP") → "kendra-mcp-mcp"
        """
        return f"{cls._sanitize_prompt_name(mcp_name)}-mcp"

    # ── Pull MCP prompt (shared across agents) ────────────────────────────

    async def get_mcp_prompt(self, mcp_server_name: str) -> Optional[str]:
        """Pull a shared MCP prompt from LangSmith by server name.

        Uses get_mcp_prompt_name() to derive the LangSmith key.
        Returns cached version if available. Failures (404 / empty) are cached
        via _MISS so subsequent calls return immediately without an HTTP round-trip.
        """
        prompt_name = self.get_mcp_prompt_name(mcp_server_name)
        cached = self._cache.get(prompt_name)
        if cached is _MISS:
            return None
        if cached is not None:
            logger.debug(f"Using cached MCP prompt: {prompt_name}")
            return cached

        try:
            prompt_obj = await asyncio.to_thread(
                self.client.pull_prompt,
                _qualify_prompt_name(prompt_name),
                dangerously_pull_public_prompt=_TRUST_PUBLIC_PROMPT_PULL,
            )
            prompt_text = self._extract_prompt_text(prompt_obj)
            if prompt_text:
                self._cache.set(prompt_name, prompt_text)
                logger.info(f"Pulled MCP prompt from LangSmith: {prompt_name} ({len(prompt_text)} chars)")
                return prompt_text
            else:
                logger.warning(f"Empty MCP prompt from LangSmith: {prompt_name}")
                self._cache.set(prompt_name, _MISS)
                return None
        except Exception as e:
            logger.exception("LangSmith MCP prompt pull failed",
                         prompt_name=prompt_name,
                         **error_log_fields(e, default_code=ErrorCode.PROMPT_FETCH_FAILED))
            emit_metric("LangSmithPromptFailure", 1, unit="Count", dimensions={"prompt_name": prompt_name})
            self._cache.set(prompt_name, _MISS)
            return None

    # ── Helpers ────────────────────────────────────────────────────────────

    def _extract_prompt_text(self, prompt_obj) -> Optional[str]:
        """Extract prompt text from various LangSmith prompt object formats."""
        if prompt_obj is None:
            return None

        try:
            # ChatPromptTemplate
            if hasattr(prompt_obj, "messages"):
                for message in prompt_obj.messages:
                    if hasattr(message, "prompt") and hasattr(message.prompt, "template"):
                        return message.prompt.template
                    elif hasattr(message, "content"):
                        return message.content

            # Simple template
            if hasattr(prompt_obj, "template"):
                return prompt_obj.template

            # Dict
            if isinstance(prompt_obj, dict):
                return prompt_obj.get("template") or prompt_obj.get("content")

            return str(prompt_obj)
        except Exception as e:
            logger.exception("Failed to extract prompt text", **error_log_fields(e, default_code=ErrorCode.PROMPT_FETCH_FAILED))
            return None

    def invalidate_cache(self, prompt_name: Optional[str] = None):
        self._cache.clear(prompt_name)
        self._chain_cache.clear(prompt_name)
        logger.info(f"Invalidated prompt cache: {prompt_name or 'ALL'}")
