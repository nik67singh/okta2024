"""Two console helpers shared across layers.

``truncate`` is needed by ``core/execution.py``'s retry logging and by
``offline/reporting.py``'s tables; ``sep`` by the offline batch runner and its
reports. Keeping them here is what lets ``core`` avoid importing from ``offline``.
"""
from __future__ import annotations


def sep(char: str = "=", width: int = 78) -> None:
    print(char * width)


def truncate(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"
