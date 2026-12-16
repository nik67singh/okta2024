"""
Object Parser — Generic object manipulation helpers.

Usage:
    from framework.utils import ObjectParser

    merged = ObjectParser.merge_object(source, target)
    unique = ObjectParser.filter_distinct(records, "id")
"""

import logging
from typing import Dict, List, Set, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class ObjectParser:
    """Static helpers for merging, filtering, and extracting from object lists."""

    @staticmethod
    def merge_object(source: object, target: object) -> object:
        """Copy non-None fields from *source* into *target* and return *target*."""
        for field in vars(source):
            value = getattr(source, field)
            if value is not None:
                setattr(target, field, value)
        return target

    @staticmethod
    def filter_distinct(object_list: List[T], field_name: str) -> List[T]:
        """Return a de-duplicated list, keeping the first occurrence per *field_name*."""
        seen: set = set()
        result: List[T] = []
        for obj in object_list:
            value = getattr(obj, field_name, None)
            if value not in seen:
                seen.add(value)
                result.append(obj)
        return result

    @staticmethod
    def extract_map(records: List[T], key_field: str) -> Dict[str, T]:
        """Build ``{field_value: object}`` from a list."""
        return {str(getattr(x, key_field)): x for x in records}

    @staticmethod
    def extract_set(records: List[T], field_name: str) -> Set[str]:
        """Extract a set of string values for *field_name*."""
        return {str(getattr(r, field_name)) for r in records}

    # ── Backward-compat aliases ──────────────────────────────────────
    filter_list_by_distinct_field_value = filter_distinct
    extract_map_by_field = extract_map
    extract_hashset_by_field = extract_set
