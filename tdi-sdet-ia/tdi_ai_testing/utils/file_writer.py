"""
File Writer — Write text, CSV, and object data to files.

Usage:
    from framework.utils import FileWriter

    FileWriter.write_text("output.txt", "hello world")
    FileWriter.write_objects_to_csv("out.csv", MyModel, data_list)
"""

import csv
import logging
import os
from typing import Any, List, Optional

logger = logging.getLogger(__name__)


class FileWriter:
    """Static helpers for writing files."""

    # ------------------------------------------------------------------
    # Object → CSV
    # ------------------------------------------------------------------
    @staticmethod
    def write_objects_to_csv(
        file_path: str,
        object_class: type,
        data: List[Any],
        apply_quote: bool = False,
    ) -> None:
        """Write a list of objects to a CSV file (overwrite if it exists)."""
        columns = list(vars(object_class()))
        FileWriter._write_csv(
            append=False,
            file_path=file_path,
            data=data,
            columns=columns,
            apply_quote=apply_quote,
        )

    @staticmethod
    def append_objects_to_csv(
        file_path: str,
        object_class: type,
        data: List[Any],
        apply_quote: bool = False,
    ) -> None:
        """Append a list of objects to an existing CSV (or create a new one)."""
        columns = list(vars(object_class()))
        FileWriter._write_csv(
            append=True,
            file_path=file_path,
            data=data,
            columns=columns,
            apply_quote=apply_quote,
        )

    @staticmethod
    def write_objects_to_csv_with_columns(
        file_path: str,
        object_class: type,
        data: List[Any],
        columns: List[str],
        apply_quote: bool = False,
    ) -> None:
        """Write objects to CSV with an explicit column list (overwrite)."""
        if os.path.exists(file_path):
            os.remove(file_path)
        FileWriter._write_csv(
            append=False,
            file_path=file_path,
            data=data,
            columns=columns,
            apply_quote=apply_quote,
        )

    @staticmethod
    def append_objects_to_csv_with_columns(
        file_path: str,
        object_class: type,
        data: List[Any],
        columns: List[str],
        apply_quote: bool = False,
    ) -> None:
        """Append objects to an existing CSV with explicit columns."""
        FileWriter._write_csv(
            append=True,
            file_path=file_path,
            data=data,
            columns=columns,
            apply_quote=apply_quote,
        )

    # ------------------------------------------------------------------
    # Plain text
    # ------------------------------------------------------------------
    @staticmethod
    def write_text(file_path: str, text: str) -> None:
        """Write (overwrite) a single text line to a file."""
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(text + "\n")

    @staticmethod
    def append_text(file_path: str, text: str) -> None:
        """Append a single text line to a file."""
        mode = "a" if os.path.exists(file_path) else "w"
        with open(file_path, mode, encoding="utf-8") as f:
            f.write(text + "\n")

    @staticmethod
    def write_lines(file_path: str, lines: List[str]) -> None:
        """Write (overwrite) a list of lines to a file."""
        with open(file_path, "w", encoding="utf-8") as f:
            for line in lines:
                f.write(line + "\n")

    @staticmethod
    def append_lines(file_path: str, lines: List[str]) -> None:
        """Append a list of lines to a file."""
        mode = "a" if os.path.exists(file_path) else "w"
        with open(file_path, mode, encoding="utf-8") as f:
            for line in lines:
                f.write(line + "\n")

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    @staticmethod
    def _write_csv(
        append: bool,
        file_path: str,
        data: List[Any],
        columns: List[str],
        apply_quote: bool = False,
    ) -> None:
        file_exists = os.path.exists(file_path)
        mode = "a" if append and file_exists else "w"
        quoting = csv.QUOTE_ALL if apply_quote else csv.QUOTE_MINIMAL
        with open(file_path, mode, newline="", encoding="utf-8") as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=columns, quoting=quoting)
            if not append or not file_exists:
                writer.writeheader()
            for obj in data:
                writer.writerow({col: getattr(obj, col, "") for col in columns})

    # ── Backward-compat aliases ──────────────────────────────────────
    write_object_to_csv_override_if_exist = write_objects_to_csv
    write_or_append_object_to_existing_csv = append_objects_to_csv
    write_object_to_csv_override_if_exist_with_columns = write_objects_to_csv_with_columns
    write_object_to_csv_append_if_exist = append_objects_to_csv_with_columns
    write_string_to_file_override = write_text
    write_string_to_file_append = append_text
    write_list_string_to_file_override = write_lines
    write_list_string_to_file_append = append_lines
