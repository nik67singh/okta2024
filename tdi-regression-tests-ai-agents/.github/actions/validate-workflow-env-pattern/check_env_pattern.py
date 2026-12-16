#!/usr/bin/env python3
"""Check that each given workflow YAML declares the shared baseline `env:` keys.

Every suite workflow under .github/workflows/ (okta-one-*, external-cs-*, udp-*) is
expected to carry this baseline set in its top-level `env:` block — see any existing
suite workflow (e.g. okta-one-smoke.yml) for the reference shape:

    AWS_PROFILE, AWS_REGION, SECRET_NAME_LOCATOR, TEST_ENV, PROJECT_NAME,
    TEST_CATEGORY, CLOUDFRONT_SECRET_NAME, TEST_REPORT_NAME

Extra suite-specific keys (PLAYWRIGHT_HEADLESS, SMOKE_TIMEOUT, ...) are always allowed —
this only ever flags MISSING required keys, never extras. The caller is responsible for
excluding any file that isn't expected to carry this env: shape (e.g. a build/publish
workflow or this check's own workflow) via its own ignore list.

Usage: check_env_pattern.py <file1.yml> [file2.yml ...]
Exits 1 and prints one line per (file, missing key) if anything is missing.
"""

from __future__ import annotations

import sys

import yaml

REQUIRED_ENV_KEYS = [
    "AWS_PROFILE",
    "AWS_REGION",
    "SECRET_NAME_LOCATOR",
    "TEST_ENV",
    "PROJECT_NAME",
    "TEST_CATEGORY",
    "CLOUDFRONT_SECRET_NAME",
    "TEST_REPORT_NAME",
]


def check_file(path: str) -> list[str]:
    """Return a list of problem strings for this file (empty if it's fine)."""
    try:
        with open(path, encoding="utf-8") as fh:
            doc = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        return [f"{path}: could not parse YAML: {exc}"]
    except OSError as exc:
        return [f"{path}: could not read file: {exc}"]

    if not isinstance(doc, dict):
        return [f"{path}: top-level YAML is not a mapping — cannot check env:"]

    # PyYAML parses the bare `on:` key as the boolean True, not the string "on".
    env_block = doc.get("env")
    if not isinstance(env_block, dict):
        return [f"{path}: missing top-level `env:` block"]

    missing = [key for key in REQUIRED_ENV_KEYS if key not in env_block]
    if not missing:
        return []
    return [f"{path}: missing required env key `{key}`" for key in missing]


def main(argv: list[str]) -> int:
    if not argv:
        print("No files given — nothing to check.")
        return 0

    problems: list[str] = []
    for path in argv:
        problems.extend(check_file(path))

    if problems:
        print("❌ Workflow env: pattern check failed:\n")
        for line in problems:
            print(f"  - {line}")
        print(
            "\nEvery suite workflow must declare the shared baseline env: keys "
            f"({', '.join(REQUIRED_ENV_KEYS)}). See any existing okta-one-*/"
            "external-cs-*/udp-* suite workflow for the reference shape."
        )
        return 1

    print(f"✅ All {len(argv)} file(s) declare the required env: keys.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
