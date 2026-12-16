#!/usr/bin/env python3
"""Local tests for AppConfig feature-flag JSON validation (DPE-448).

Mirrors the structural checks embedded in appconfig-flag-promotion and
exercises the chart JSON Schema. Run from repo root:

  python3 scripts/test-appconfig-feature-flags-schema.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = (
    ROOT
    / "k8s/charts/agents-platform-workflow-templates/files/appconfig-feature-flags.schema.json"
)

_ATTR_TYPES = ("string", "number", "boolean", "array")


def structural_validate(data: dict) -> None:
    """Same assertions as appconfig-flag-promotion fetch-and-validate."""
    assert isinstance(data, dict), "top-level must be an object"
    assert data.get("version") == "1", 'version must be "1"'
    flags = data.get("flags")
    assert isinstance(flags, dict) and flags, "flags must be a non-empty object"
    for k, v in flags.items():
        assert isinstance(v, dict), "flag %r must be an object" % k
        assert isinstance(v.get("name"), str) and v["name"], (
            "flag %r needs a non-empty string name" % k
        )
        attrs = v.get("attributes") or {}
        assert isinstance(attrs, dict), "flag %r attributes must be an object" % k
        for ak, av in attrs.items():
            assert isinstance(av, dict), "flag %r attribute %r must be an object" % (k, ak)
            cons = av.get("constraints")
            assert isinstance(cons, dict), (
                "flag %r attribute %r needs constraints (AWS rejects empty {})" % (k, ak)
            )
            assert cons.get("type") in _ATTR_TYPES, (
                "flag %r attribute %r constraints.type must be one of %s"
                % (k, ak, list(_ATTR_TYPES))
            )
    values = data.get("values", {})
    assert isinstance(values, dict), "values must be an object"
    for k, v in values.items():
        assert k in flags, "values key %r is not defined in flags" % k
        assert isinstance(v, dict), "values[%r] must be an object" % k
        if "enabled" in v:
            assert isinstance(v["enabled"], bool), "values[%r].enabled must be a boolean" % k
        declared = flags[k].get("attributes") or {}
        for ak, aval in v.items():
            if ak == "enabled":
                continue
            assert ak in declared, (
                "values[%r] has attribute %r not declared under flags[%r].attributes"
                % (k, ak, k)
            )
            atype = declared[ak].get("constraints", {}).get("type")
            if atype == "number":
                assert isinstance(aval, (int, float)) and not isinstance(aval, bool), (
                    "values[%r].%r must be a number" % (k, ak)
                )
            elif atype == "boolean":
                assert isinstance(aval, bool), "values[%r].%r must be a boolean" % (k, ak)
            elif atype == "string":
                assert isinstance(aval, str), "values[%r].%r must be a string" % (k, ak)
            elif atype == "array":
                assert isinstance(aval, list), "values[%r].%r must be an array" % (k, ak)


GOOD = {
    "version": "1",
    "flags": {
        "studio_demo_flag": {
            "name": "studio_demo_flag",
            "description": "demo",
            "attributes": {
                "rollout_percent": {
                    "constraints": {"type": "number", "required": False}
                }
            },
        }
    },
    "values": {"studio_demo_flag": {"enabled": True, "rollout_percent": 50}},
}

BAD_EMPTY_ATTR = {
    "version": "1",
    "flags": {
        "studio_demo_flag": {
            "name": "studio_demo_flag",
            "attributes": {"rollout_percent": {}},
        }
    },
    "values": {"studio_demo_flag": {"enabled": True, "rollout_percent": 50}},
}

BAD_UNDECLARED_ATTR = {
    "version": "1",
    "flags": {"studio_demo_flag": {"name": "studio_demo_flag"}},
    "values": {"studio_demo_flag": {"enabled": True, "rollout_percent": 50}},
}

BAD_WRONG_TYPE = {
    "version": "1",
    "flags": {
        "studio_demo_flag": {
            "name": "studio_demo_flag",
            "attributes": {
                "rollout_percent": {"constraints": {"type": "number", "required": False}}
            },
        }
    },
    "values": {"studio_demo_flag": {"enabled": True, "rollout_percent": "50"}},
}

GOOD_GLOBAL = {
    "version": "1",
    "flags": {"simple_flag": {"name": "simple_flag"}},
    "values": {"simple_flag": {"enabled": False}},
}


def expect_fail(label: str, data: dict) -> None:
    try:
        structural_validate(data)
    except AssertionError as e:
        print(f"  PASS structural rejects {label}: {e}")
        return
    raise SystemExit(f"FAIL: expected structural reject for {label}")


def expect_pass(label: str, data: dict) -> None:
    structural_validate(data)
    print(f"  PASS structural accepts {label}")


def main() -> int:
    schema = json.loads(SCHEMA_PATH.read_text())
    print(f"schema: {SCHEMA_PATH}")

    print("\n== structural ==")
    expect_pass("good constrained", GOOD)
    expect_pass("good global on/off", GOOD_GLOBAL)
    expect_fail("empty attribute {}", BAD_EMPTY_ATTR)
    expect_fail("undeclared attribute value", BAD_UNDECLARED_ATTR)
    expect_fail("wrong attribute type", BAD_WRONG_TYPE)

    print("\n== jsonschema (if installed) ==")
    try:
        import jsonschema
    except ImportError:
        print("  SKIP jsonschema not installed")
    else:
        jsonschema.validate(GOOD, schema)
        jsonschema.validate(GOOD_GLOBAL, schema)
        print("  PASS schema accepts good / global")
        for label, data in (
            ("empty attribute {}", BAD_EMPTY_ATTR),
            ("wrong attribute type (structural-only)", BAD_WRONG_TYPE),
        ):
            try:
                jsonschema.validate(data, schema)
                if label.startswith("empty"):
                    raise SystemExit(f"FAIL: schema should reject {label}")
                print(f"  NOTE schema does not catch {label} (structural does)")
            except jsonschema.ValidationError as e:
                print(f"  PASS schema rejects {label}: {e.message}")

    # Optional: okta-one studio files if checked out as sibling
    sibling = ROOT.parent / "okta-one/config/feature-flags/okta-one-studio"
    if sibling.is_dir():
        print(f"\n== sibling okta-one studio flags ({sibling}) ==")
        for p in sorted(sibling.glob("*.json")):
            data = json.loads(p.read_text())
            structural_validate(data)
            try:
                import jsonschema

                jsonschema.validate(data, schema)
            except ImportError:
                pass
            print(f"  PASS {p.name}")
    else:
        print("\n== sibling okta-one studio flags SKIP (not found) ==")

    print("\nALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
