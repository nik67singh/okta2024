"""
Unit tests for tdi_ai_testing.locust.config_loader.

Coverage
--------
1. validate_profile — default-filling, explicit-value preservation, schema
   errors (jsonschema.ValidationError), and custom cross-field ValueError
   checks for ip_spoofing network_3/host ranges, including disabled spoofing
2. import_defaults — direct recursive default-merging behavior
3. load_profile — file I/O wrapper around validate_profile
"""

import copy

import pytest
import yaml
from jsonschema.exceptions import ValidationError

from tdi_ai_testing.locust.config_loader import (
    _SCHEMA_PATH,
    import_defaults,
    load_profile,
    validate_profile,
)

# Root `required` is exactly [agent, endpoints]; `agent` requires only [slug, host] —
# every other section is optional and gets filled in by import_defaults.
MINIMAL_PROFILE = {
    "agent": {"slug": "test-agent", "host": "https://app.invalid"},
    "endpoints": {"chat": "/v1/chat", "stream": "/v1/chat/stream"},
}


def _minimal():
    return copy.deepcopy(MINIMAL_PROFILE)


def _schema():
    with open(_SCHEMA_PATH) as f:
        return yaml.safe_load(f)


# ─── 1. validate_profile ───────────────────────────────────────────────────────

class TestValidateProfileDefaults:
    def test_fills_in_missing_defaults(self):
        result = validate_profile(_minimal())
        assert result["one_shot"] is False
        assert result["requests_per_query"] == 1
        assert result["ip_spoofing"]["spoof"] is True
        assert result["agent"]["query_methods"] == "query_methods.py"
        assert len(result["rps_stages"]) == 6
        assert len(result["stress_stages"]) == 5

    def test_preserves_explicit_values(self):
        profile = _minimal()
        profile["agent"]["query_methods"] = "custom_methods.py"
        result = validate_profile(profile)
        assert result["agent"]["query_methods"] == "custom_methods.py"


class TestValidateProfileSchemaErrors:
    def test_missing_required_field_raises_validation_error(self):
        profile = _minimal()
        del profile["endpoints"]
        with pytest.raises(ValidationError):
            validate_profile(profile)

    def test_invalid_enum_value_raises_validation_error(self):
        profile = _minimal()
        profile["test_mode"] = "bogus"
        with pytest.raises(ValidationError):
            validate_profile(profile)


class TestValidateProfileCrossFieldChecks:
    def test_ip_spoofing_host_range_is_validated_when_disabled(self):
        profile = _minimal()
        profile["ip_spoofing"] = {
            "spoof": False,
            "address": {"host_min": 200, "host_max": 100},
        }
        with pytest.raises(ValueError, match="host_max must be greater than or equal to host_min"):
            validate_profile(profile)

    def test_ip_spoofing_network_3_range_raises_value_error(self):
        profile = _minimal()
        profile["ip_spoofing"] = {
            "spoof": True,
            "address": {"network_3_min": 200, "network_3_max": 100},
        }
        with pytest.raises(ValueError, match="network_3_max must be greater than or equal to network_3_min"):
            validate_profile(profile)

    def test_ip_spoofing_host_range_raises_value_error(self):
        profile = _minimal()
        profile["ip_spoofing"] = {
            "spoof": True,
            "address": {"host_min": 200, "host_max": 100},
        }
        with pytest.raises(ValueError, match="host_max must be greater than or equal to host_min"):
            validate_profile(profile)


# ─── 2. import_defaults ────────────────────────────────────────────────────────

class TestImportDefaults:
    def test_fills_nested_defaults_from_empty_dict(self):
        result = import_defaults({}, _schema())
        assert result["ip_spoofing"]["address"]["network_1"] == 222
        assert result["ip_spoofing"]["address"]["host_max"] == 254

    def test_does_not_clobber_provided_nested_value(self):
        result = import_defaults({"ip_spoofing": {"address": {"network_1": 99}}}, _schema())
        assert result["ip_spoofing"]["address"]["network_1"] == 99
        # Sibling defaults still get filled in alongside the explicit value.
        assert result["ip_spoofing"]["address"]["network_2"] == 2


# ─── 3. load_profile ────────────────────────────────────────────────────────────

class TestLoadProfile:
    def test_reads_and_validates_yaml_file(self, tmp_path):
        profile_path = tmp_path / "load_profile.yml"
        profile_path.write_text(yaml.safe_dump(MINIMAL_PROFILE))

        result = load_profile(str(profile_path))

        assert result["agent"]["slug"] == "test-agent"
        assert result["test_mode"] == "rps"
        assert result["worker_pool"] == {
            "expected_workers": 4,
            "pool_multiplier": 30,
            "max_users_per_worker": 150,
        }

    def test_missing_file_raises_file_not_found_error(self):
        with pytest.raises(FileNotFoundError):
            load_profile("/nonexistent/load_profile.yml")
