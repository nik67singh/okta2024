"""Atomic JSON-backed cache of AI-healed selectors.

Checked into git so healed entries show up in PR diffs — a healed entry is a
signal that a human should update the real selector in source and clear it,
not a permanent replacement for the hardcoded candidate list.

Concurrency: writers hold an exclusive ``flock`` across the whole
load-modify-write, not just the rename. The atomic rename alone only guarantees a
reader never sees half-written JSON; it does nothing about a lost update, where two
processes load the same cache, each add a different key, and the second
``os.replace`` silently discards the first one's entry. That is a real interleaving
here, not a theoretical one: nine modules in this suite resolve locators, the UI
suites are run with pytest-xdist in places, and the ServiceNow/HITL rotation shards
across parallel jobs — any two of those healing at once would race.
"""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Iterator, List, Optional

def default_cache_path() -> Path:
    """``TDI_SELECTOR_CACHE`` if set, else ``./selector_cache.json`` (resolved when a heal happens, not at import).

    Commit the file in your test repo so healed selectors show up in PR diffs.
    """
    return Path(os.environ.get("TDI_SELECTOR_CACHE") or (Path.cwd() / "selector_cache.json"))


# Kept for callers that imported the old constant; prefer default_cache_path().
DEFAULT_CACHE_PATH = None

# Lock file sits beside the cache. Kept separate from the cache itself because the
# cache is replaced via rename — locking the file we are about to unlink from under
# ourselves would release the lock early and let a second writer in.
_LOCK_SUFFIX = ".lock"


def _lock_path(cache_path: Path) -> Path:
    return cache_path.with_name(cache_path.name + _LOCK_SUFFIX)


@contextmanager
def _exclusive_lock(cache_path: Path) -> Iterator[None]:
    """Hold an exclusive advisory lock on the cache for the duration of the block.

    ``flock`` is process-safe on the same host and blocks rather than failing, which
    is what we want: a heal is rare and slow (a Bedrock round trip), so waiting for a
    sibling to finish costs nothing. It is advisory and per-host — two runners on
    different machines writing the same path over a shared filesystem would still
    race, but nothing in this repo does that (each CI job has its own checkout).
    """
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    lock_file = _lock_path(cache_path)
    # 'a' so concurrent openers never truncate each other's lock file.
    with open(lock_file, "a") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _load(cache_path: Path) -> Dict[str, Dict]:
    if not cache_path.exists():
        return {}
    try:
        with open(cache_path) as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def get_cached_selector(key: str, cache_path: Optional[Path] = None) -> Optional[str]:
    """Return the last healed selector for `key`, or None if never healed.

    Deliberately unlocked. A single ``json.load`` either sees the pre-rename file or
    the post-rename one — never a partial write — so a reader cannot be corrupted by
    a concurrent writer, and taking the exclusive lock here would serialise every
    resolve_locator call behind any in-flight heal.
    """
    entry = _load(Path(cache_path) if cache_path else default_cache_path()).get(key)
    return entry["selector"] if entry else None


def save_healed_selector(
    key: str,
    selector: str,
    original_candidates: List[str],
    confidence: Optional[int],
    healed_at: str,
    cache_path: Optional[Path] = None,
) -> None:
    """Persist a healed selector without losing a concurrent writer's entry.

    The lock spans load -> modify -> rename, so a second writer re-reads the file
    *after* the first one's rename and therefore sees its key. The rename itself
    stays atomic so readers never observe partial JSON.
    """
    cache_path = Path(cache_path) if cache_path else default_cache_path()
    with _exclusive_lock(cache_path):
        cache = _load(cache_path)
        cache[key] = {
            "selector": selector,
            "healed": True,
            "original_candidates": original_candidates,
            "healed_at": healed_at,
            "confidence": confidence,
        }
        fd, tmp_path = tempfile.mkstemp(
            dir=cache_path.parent, prefix=".selector_cache_", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(cache, f, indent=2, sort_keys=True)
                f.write("\n")
            os.replace(tmp_path, cache_path)
        except Exception:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise
