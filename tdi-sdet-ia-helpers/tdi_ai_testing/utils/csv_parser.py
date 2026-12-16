"""
CSV Parser — Read and transform CSV data into Python objects, dicts, or raw rows.

Usage:
    from framework.utils import CsvParser

    rows = CsvParser.read_all_rows("data.csv")
    objs = CsvParser.read_to_objects(MyModel, "data.csv")
"""

import csv
import logging
from io import StringIO
from typing import Any, Dict, Hashable, List, Optional, Type, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class CsvParser:
    """Static helpers for CSV reading and object mapping."""

    # ------------------------------------------------------------------
    # Raw CSV reads
    # ------------------------------------------------------------------
    @staticmethod
    def read_all_rows(file_path: str) -> Optional[List[Dict[str, Any]]]:
        """Read a CSV file and return a list of dicts (one per row)."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return list(csv.DictReader(f))
        except Exception as e:
            logger.error("Failed to read CSV rows from '%s': %s", file_path, e)
            return None

    @staticmethod
    def read_column_headers(file_path: str) -> Optional[List[str]]:
        """Return the first row of a CSV as a list of header strings."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return next(csv.reader(f))
        except Exception as e:
            logger.error("Failed to read CSV headers from '%s': %s", file_path, e)
            return None

    @staticmethod
    def read_column_headers_raw(file_path: str) -> Optional[str]:
        """Return the raw first line of the file (no parsing)."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.readline().strip()
        except Exception as e:
            logger.error("Failed to read raw header from '%s': %s", file_path, e)
            return None

    # ------------------------------------------------------------------
    # Object mapping
    # ------------------------------------------------------------------
    @staticmethod
    def read_to_objects(object_class: Type[T], file_path: str) -> Optional[List[T]]:
        """Read a CSV file into a list of *object_class* instances (via pandas)."""
        try:
            import pandas as pd

            df = pd.read_csv(file_path)
            return [object_class(**row) for row in df.to_dict(orient="records")]
        except Exception as e:
            logger.error("Failed to map CSV to %s from '%s': %s", object_class.__name__, file_path, e)
            return None

    @staticmethod
    def read_to_objects_from_string(
        object_class: Type[T], content: str
    ) -> Optional[List[T]]:
        """Parse CSV *content* (string) into a list of *object_class* instances."""
        try:
            import pandas as pd

            df = pd.read_csv(StringIO(content))
            return [object_class(**row) for row in df.to_dict(orient="records")]
        except Exception as e:
            logger.error("Failed to parse CSV string to %s: %s", object_class.__name__, e)
            return None

    @staticmethod
    def read_to_object_map(
        object_class: Type[T], map_by_field: str, file_path: str
    ) -> Optional[Dict[Hashable, T]]:
        """Read a CSV file into a dict keyed by *map_by_field*."""
        try:
            objects = CsvParser.read_to_objects(object_class, file_path)
            if objects is None:
                return None
            return {getattr(obj, map_by_field): obj for obj in objects}
        except Exception as e:
            logger.error("Failed to build object map from '%s': %s", file_path, e)
            return None

    @staticmethod
    def read_dynamic(
        file_path: str, map_by_field: Optional[str] = None
    ) -> Any:
        """
        Read a CSV into dicts (list or keyed map).

        If *map_by_field* is provided the result is ``{field_value: row_dict}``.
        Otherwise a plain ``list[dict]`` is returned.
        """
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                if map_by_field:
                    return {row[map_by_field]: row for row in reader}
                return list(reader)
        except Exception as e:
            logger.error("Failed dynamic read from '%s': %s", file_path, e)
            return None

    # ── Backward-compat aliases ──────────────────────────────────────
    read_all_test_cases = read_all_rows
    read_all_object_data_without_custom_mapping = read_to_objects
    read_all_object_data_to_map = read_to_object_map
    read_all_dynamic_object_data_from_csv = read_dynamic
    read_all_object_data_from_string = read_to_objects_from_string
    get_column_headers_list_in_file = read_column_headers
    get_column_headers_in_file = read_column_headers_raw
