"""Validate a tdi-test-gen intake file before any test is generated.

Prints PASS, or BLOCKED followed by one reason per line, and exits 0 / 2.
Standard library only, so it runs in any repo without installing anything.

    python validate_intake.py <intake.json> [--repo-root DIR] [--json]

Paths inside the intake are relative to the repo root. By default that is the
nearest parent directory of the intake file that contains a ``.git`` entry.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "intake.schema.json"

# Placeholder answers that mean "nobody decided this yet".
PLACEHOLDERS = {"missing", "tbd", "todo", "?", "unknown", "n/a"}

# Strings that look like a real credential rather than an env var name.
SECRET_PATTERNS = [
    re.compile(r"^eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),  # JWT
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{16,}"),       # "Bearer <token>"
    # "password: hunter2xyz" - but not "secret = MY_SECRET_ENV" (an env var name is fine)
    re.compile(r"\b(?i:password|passwd|secret|api[_-]?key)\s*[:=]\s*(?![A-Z][A-Z0-9_]*(?:\s|$))\S{8,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),                          # AWS access key id
]


# ---------------------------------------------------------------------------
# A small JSON-Schema subset: type, enum, required, properties, items,
# pattern, minLength, minItems. Enough for intake.schema.json, no dependency.
# ---------------------------------------------------------------------------
_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
}


def schema_errors(value, schema: dict, where: str = "intake") -> list[str]:
    errors: list[str] = []
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{where}: {value!r} is not one of {schema['enum']}")
        return errors
    expected_type = schema.get("type")
    if expected_type and not isinstance(value, _TYPES[expected_type]):
        errors.append(f"{where}: expected {expected_type}, got {type(value).__name__}")
        return errors
    if isinstance(value, str):
        if len(value.strip()) < schema.get("minLength", 0):
            errors.append(f"{where}: must not be empty")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{where}: {value!r} does not match {schema['pattern']}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{where}: needs at least {schema['minItems']} item(s)")
        if "items" in schema:
            for i, item in enumerate(value):
                errors += schema_errors(item, schema["items"], f"{where}[{i}]")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{where}: missing required field '{key}'")
        for key, sub_schema in schema.get("properties", {}).items():
            if key in value:
                errors += schema_errors(value[key], sub_schema, f"{where}.{key}")
    return errors


def find_repo_root(start: Path) -> Path:
    for folder in [start, *start.parents]:
        if (folder / ".git").exists():
            return folder
    return start


def walk_strings(value, where: str = "intake"):
    """Yield (location, string) for every string anywhere in the intake."""
    if isinstance(value, str):
        yield where, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from walk_strings(item, f"{where}.{key}")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from walk_strings(item, f"{where}[{i}]")


def rule_errors(intake: dict, repo_root: Path) -> list[str]:
    """Checks that a JSON schema cannot express."""
    errors: list[str] = []
    requirements = intake.get("requirements", [])
    test_types = intake.get("test_types", [])

    ids = [r.get("id") for r in requirements]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        errors.append(f"duplicate requirement ids: {duplicates}")

    for req in requirements:
        rid = req.get("id", "?")
        if req.get("type") not in test_types:
            errors.append(f"{rid}: type '{req.get('type')}' is not listed in test_types {test_types}")
        if req.get("type") == "api":
            mode = req.get("api_mode")
            if mode not in ("in_process", "live"):
                errors.append(f"{rid}: api requirement needs api_mode 'in_process' or 'live'")
            elif mode not in intake.get("api", {}):
                errors.append(f"{rid}: api_mode '{mode}' needs an 'api.{mode}' section")
        if req.get("type") == "ui":
            auth = req.get("ui_auth")
            if auth not in ("none", "shared_session", "dedicated_login"):
                errors.append(f"{rid}: ui requirement needs ui_auth 'none', 'shared_session' or 'dedicated_login'")
            if "ui" not in intake:
                errors.append(f"{rid}: ui requirement needs a 'ui' section")
            elif auth in ("shared_session", "dedicated_login") and not intake["ui"].get("secret_name_env"):
                errors.append(f"{rid}: ui_auth '{auth}' needs ui.secret_name_env (the env var NAME that selects the credentials secret)")

    for test_type in test_types:
        if not any(r.get("type") == test_type for r in requirements):
            errors.append(f"test type '{test_type}' has no requirements")
    if "unit" in test_types and "unit" not in intake:
        errors.append("test_types includes 'unit' but there is no 'unit' section")

    live = intake.get("api", {}).get("live", {})
    if live.get("auth") == "bearer_env" and not live.get("token_env"):
        errors.append("api.live.auth is 'bearer_env' but api.live.token_env is not set")

    for where, text in walk_strings(intake):
        if text.strip().lower() in PLACEHOLDERS:
            errors.append(f"{where}: placeholder value {text!r} - this still needs an answer")
        if any(p.search(text) for p in SECRET_PATTERNS):
            errors.append(f"{where}: looks like a credential - store an env var NAME instead")

    paths = intake.get("paths", {})
    inputs = [("paths.dev_repo", paths.get("dev_repo")), ("paths.run_dir", paths.get("run_dir"))]
    inputs += [(f"paths.source_files[{i}]", p) for i, p in enumerate(paths.get("source_files", []))]
    inputs += [(f"paths.existing_tests[{i}]", p) for i, p in enumerate(paths.get("existing_tests", []))]
    inputs += [
        (f"unit.targets[{i}].source_file", t.get("source_file"))
        for i, t in enumerate(intake.get("unit", {}).get("targets", []))
    ]
    for where, rel in inputs:
        if isinstance(rel, str) and rel and not (repo_root / rel).exists():
            errors.append(f"{where}: {(repo_root / rel).resolve()} does not exist")
    return errors


def validate(intake_path: Path, repo_root: Path | None = None) -> list[str]:
    try:
        intake = json.loads(intake_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"cannot read intake: {exc}"]
    if not isinstance(intake, dict):
        return ["intake must be a JSON object"]
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    root = repo_root or find_repo_root(intake_path.resolve().parent)
    return schema_errors(intake, schema) + rule_errors(intake, root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("intake", type=Path)
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--json", action="store_true", help="print a JSON result instead of text")
    args = parser.parse_args(argv)

    errors = validate(args.intake, args.repo_root)
    if args.json:
        print(json.dumps({"status": "BLOCKED" if errors else "PASS", "reasons": errors}, indent=2))
    elif errors:
        print("BLOCKED")
        for reason in errors:
            print(f"- {reason}")
    else:
        print("PASS")
    return 2 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
