"""
File Reader — Read text/binary files and detect line-ending formats.

Usage:
    from framework.utils import FileReader

    text = FileReader.read_text("report.txt")
    n    = FileReader.count_lines("data.csv")
"""

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


class FileReader:
    """Static helpers for reading files."""

    @staticmethod
    def read_text(file_path: str) -> Optional[str]:
        """Read the entire file contents as a UTF-8 string."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            logger.error("Failed to read text from '%s': %s", file_path, e)
            return None

    @staticmethod
    def count_lines(file_path: str) -> int:
        """Count the number of lines in a file.  Returns ``-1`` on error."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return sum(1 for _ in f)
        except Exception as e:
            logger.error("Failed to count lines in '%s': %s", file_path, e)
            return -1

    @staticmethod
    def detect_line_ending(file_path: str) -> Optional[str]:
        """
        Detect the line-ending format of a file.

        Returns one of ``'CRLF'``, ``'LF'``, ``'CR'``, or ``None``.
        """
        try:
            with open(file_path, "rb") as f:
                prev = None
                while True:
                    ch = f.read(1)
                    if not ch:
                        break
                    if ch == b"\n":
                        return "CRLF" if prev == b"\r" else "LF"
                    if prev == b"\r":
                        return "CR"
                    prev = ch
        except Exception as e:
            logger.error("Failed to detect line ending in '%s': %s", file_path, e)
        return None

    @staticmethod
    def merge_objects(default_data: Any, override_data: Any) -> Any:
        """
        Merge two objects field-by-field.  Override values win unless they are
        ``None`` or empty-string.  Special tokens: ``'NULL'`` → ``None``,
        ``'EMPTY'`` → ``''``.
        """
        result = type(default_data)()
        for field in vars(default_data):
            value1 = getattr(default_data, field)
            value2 = getattr(override_data, field, None)
            value_to_set = value1
            if value2 is not None and str(value2) != "":
                value_to_set = value2
                upper = str(value2).upper()
                if upper == "NULL":
                    value_to_set = None
                elif upper == "EMPTY":
                    value_to_set = ""
            setattr(result, field, value_to_set)
        return result

    # ── Backward-compat aliases ──────────────────────────────────────
    count_lines_in_file = count_lines
    read_all_text_file = read_text
    read_csv_to_one_string = read_text
    check_file_ending_format = detect_line_ending
