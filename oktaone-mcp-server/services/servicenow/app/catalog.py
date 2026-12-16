import json
import time
from collections.abc import Callable
from typing import Any

import requests
import structlog
from pydantic import BaseModel

from app.auth.config import CatalogConfig

logger = structlog.get_logger(__name__)


class Category(BaseModel):
    id: str
    name: str
    short_description: str | None = None


_CATALOG_KEY = "servicenow:hr_catalog"


def _catalog_to_json(categories: list[Category]) -> str:
    return json.dumps([
        {"id": c.id, "name": c.name, "short_description": c.short_description}
        for c in categories
    ])


def _catalog_from_json(raw: str) -> list[Category]:
    return [
        Category(id=i["id"], name=i["name"], short_description=i.get("short_description"))
        for i in json.loads(raw)
    ]


def fetch_categories(config: CatalogConfig) -> list[Category]:
    """Fetch and parse the HR catalog from the ServiceNow scoped API.

    Raises on non-2xx responses or a payload missing `result.items`.
    """
    url = config.base_url.rstrip("/") + config.path
    logger.info("catalog_fetch_start", url=url)
    response = requests.get(
        url=url,
        auth=(config.username, config.password),
        headers={"Accept": "application/json"},
        timeout=30,
    )
    if not (200 <= response.status_code < 300):
        raise Exception(
            f"Catalog fetch failed: {response.status_code} — {response.text[:500]}"
        )

    body: dict[str, Any] = response.json()
    try:
        items = body["result"]["items"]
    except (KeyError, TypeError) as e:
        raise ValueError(f"Malformed catalog payload: missing result.items ({e})") from e

    categories = [
        Category(
            id=item["id"],
            name=item["name"],
            short_description=item.get("short_description"),
        )
        for item in items
    ]
    logger.info("catalog_fetch_ok", count=len(categories))
    return categories


class CategoryCache:
    """In-memory catalog cache with TTL refresh.

    Lazy: the first fetch happens on the initial call to get()/by_id(), not at
    construction time. This keeps server startup non-blocking. A failed first
    fetch raises (fail-closed) so the caller sees the error immediately.
    After the first successful load, an expired entry triggers a background
    refresh on access; a failed refresh logs and keeps serving the last-good copy.
    """

    def __init__(
        self,
        config: CatalogConfig,
        fetch_fn: Callable[[CatalogConfig], list[Category]] = fetch_categories,
        l2_store: Any | None = None,
        l2_key: str = _CATALOG_KEY,
    ) -> None:
        self._config = config
        self._fetch_fn = fetch_fn
        self._l2 = l2_store
        self._l2_key = l2_key
        self._categories: list[Category] = []
        self._by_id: dict[str, Category] = {}
        self._fetched_at: float = 0.0

    def _load(self) -> None:
        categories = None
        if self._l2 is not None:
            categories = self._l2.get(self._l2_key, _catalog_from_json)
            if categories:
                logger.info("catalog_l2_hit", count=len(categories))
        if not categories:
            categories = self._fetch_fn(self._config)
            if self._l2 is not None:
                self._l2.set(self._l2_key, categories, _catalog_to_json)
        self._categories = categories
        self._by_id = {c.id: c for c in categories}
        self._fetched_at = time.monotonic()

    def _is_expired(self) -> bool:
        return (time.monotonic() - self._fetched_at) >= self._config.ttl_seconds

    def _refresh_if_stale(self) -> None:
        # Refresh is intentionally unsynchronized: it runs ~once a day in a
        # single-process server, and _load() swaps whole objects, so a rare
        # concurrent refresh only costs a redundant fetch — no locking needed.
        if not self._is_expired():
            return
        try:
            self._load()
        except Exception as e:
            logger.error("catalog_refresh_failed", error=str(e))
            # keep last-good copy

    def _ensure_loaded(self) -> None:
        if not self._categories:
            self._load()

    def get(self) -> list[Category]:
        self._ensure_loaded()
        self._refresh_if_stale()
        return self._categories

    def by_id(self) -> dict[str, Category]:
        self._ensure_loaded()
        self._refresh_if_stale()
        return self._by_id
