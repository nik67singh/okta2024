"""Filesystem location helper shared by every case package.

Each case (``hr_case/``, ``it_case/``) has its own thin ``core/paths.py`` that
calls :func:`case_dir_for` with its own ``__file__`` to derive its
``DATASET_DIR``/``RESULTS_DIR`` — "where do CSVs/results live" is a per-case
decision, but "how do you find the case's own root directory from within
``core/``" is not.
"""
from __future__ import annotations

from pathlib import Path


def case_dir_for(case_file: str) -> Path:
    """Return the case package's root directory, given one of its own files.

    ``case_file`` is expected to be a case's ``core/paths.py``'s own
    ``__file__`` — two levels up from ``.../<case>/src/core/paths.py`` is
    ``.../<case>/``.
    """
    return Path(case_file).resolve().parents[2]
