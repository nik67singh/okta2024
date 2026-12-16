"""
JSON Parser — Common JSON serialisation / deserialisation helpers.

Usage:
    from framework.utils import JsonParser

    obj = JsonParser.from_json_string(json_str, MyModel)
    s   = JsonParser.to_json_string(obj)
"""

import json
import logging
from typing import Any, Dict, Optional, Type, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class JsonParser:
    """Static helpers for JSON ↔ Python object conversion."""

    @staticmethod
    def from_json_string(json_string: str, object_class: Type[T]) -> Optional[T]:
        """Parse a JSON string into an instance of *object_class*."""
        try:
            return object_class(**json.loads(json_string))
        except Exception as e:
            logger.error("Failed to parse JSON string to %s: %s", object_class.__name__, e)
            return None

    @staticmethod
    def from_dict(mapping: Dict[str, Any], object_class: Type[T]) -> Optional[T]:
        """Create an instance of *object_class* from a dict."""
        try:
            return object_class(**mapping)
        except Exception as e:
            logger.error("Failed to map dict to %s: %s", object_class.__name__, e)
            return None

    @staticmethod
    def to_json_string(obj: Any) -> str:
        """Serialise a Python object to a JSON string."""
        try:
            return json.dumps(obj, default=lambda o: o.__dict__, skipkeys=True)
        except Exception as e:
            logger.error("Failed to serialise object to JSON: %s", e)
            return ""

    @staticmethod
    def dict_to_json_string(mapping: Dict[str, Any]) -> str:
        """Serialise a dict to a JSON string."""
        try:
            return json.dumps(mapping)
        except Exception as e:
            logger.error("Failed to serialise dict to JSON: %s", e)
            return ""

    # ── Backward-compat aliases (match old utilities.json_parser names) ──
    parse_json_string_to_object = from_json_string
    parse_map_to_object = from_dict
    parse_object_to_json_string = to_json_string
    parse_hashmap_to_json_string = dict_to_json_string
