import copy
import json

import pytest


def test_valid_intake_passes(validate_mod, valid_intake, write_intake):
    assert validate_mod.validate(write_intake(valid_intake)) == []


def test_repo_root_is_found_from_the_git_marker(validate_mod, repo):
    nested = repo / "tests" / "generated" / "deep"
    nested.mkdir(parents=True)
    assert validate_mod.find_repo_root(nested) == repo


@pytest.mark.parametrize("field", ["intake_id", "environment", "target_location", "requirements"])
def test_missing_required_field_is_blocked(validate_mod, valid_intake, write_intake, field):
    data = copy.deepcopy(valid_intake)
    del data[field]
    errors = validate_mod.validate(write_intake(data))
    assert any(f"missing required field '{field}'" in e for e in errors)


def test_unsupported_test_type_is_blocked(validate_mod, valid_intake, write_intake):
    data = copy.deepcopy(valid_intake)
    data["test_types"] = ["unit", "load"]
    errors = validate_mod.validate(write_intake(data))
    assert any("intake.test_types[1]: 'load' is not one of" in e for e in errors)


def _with_ui(data, ui_auth, secret_name_env="TEST_ENV"):
    data["test_types"] = ["unit", "api", "ui"]
    data["ui"] = {"base_url_env": "DEMO_WEB_URL", "default_base_url": "https://demo.example.com"}
    if secret_name_env:
        data["ui"]["secret_name_env"] = secret_name_env
    data["requirements"].append(
        {"id": "REQ-03", "type": "ui", "ui_auth": ui_auth, "scenario": "open /login", "expected": "button visible"}
    )
    return data


@pytest.mark.parametrize("ui_auth", ["none", "shared_session", "dedicated_login"])
def test_valid_ui_requirements_pass(validate_mod, valid_intake, write_intake, ui_auth):
    data = _with_ui(copy.deepcopy(valid_intake), ui_auth)
    assert validate_mod.validate(write_intake(data)) == []


def test_ui_requirement_needs_ui_auth(validate_mod, valid_intake, write_intake):
    data = _with_ui(copy.deepcopy(valid_intake), "none")
    del data["requirements"][2]["ui_auth"]
    errors = validate_mod.validate(write_intake(data))
    assert "REQ-03: ui requirement needs ui_auth 'none', 'shared_session' or 'dedicated_login'" in errors


def test_ui_requirement_needs_ui_section(validate_mod, valid_intake, write_intake):
    data = _with_ui(copy.deepcopy(valid_intake), "none")
    del data["ui"]
    errors = validate_mod.validate(write_intake(data))
    assert "REQ-03: ui requirement needs a 'ui' section" in errors


def test_authenticated_ui_needs_secret_name_env(validate_mod, valid_intake, write_intake):
    data = _with_ui(copy.deepcopy(valid_intake), "shared_session", secret_name_env=None)
    errors = validate_mod.validate(write_intake(data))
    assert any(e.startswith("REQ-03: ui_auth 'shared_session' needs ui.secret_name_env") for e in errors)

    data = _with_ui(copy.deepcopy(valid_intake), "none", secret_name_env=None)
    assert validate_mod.validate(write_intake(data)) == []


def test_duplicate_requirement_ids_are_blocked(validate_mod, valid_intake, write_intake):
    data = copy.deepcopy(valid_intake)
    data["requirements"][1]["id"] = "REQ-01"
    errors = validate_mod.validate(write_intake(data))
    assert "duplicate requirement ids: ['REQ-01']" in errors


def test_empty_expected_result_is_blocked(validate_mod, valid_intake, write_intake):
    data = copy.deepcopy(valid_intake)
    data["requirements"][0]["expected"] = "   "
    errors = validate_mod.validate(write_intake(data))
    assert "intake.requirements[0].expected: must not be empty" in errors


@pytest.mark.parametrize("placeholder", ["TBD", "missing", "?"])
def test_placeholder_answers_are_blocked(validate_mod, valid_intake, write_intake, placeholder):
    data = copy.deepcopy(valid_intake)
    data["requirements"][0]["expected"] = placeholder
    errors = validate_mod.validate(write_intake(data))
    assert any("placeholder value" in e and "requirements[0].expected" in e for e in errors)


def test_requirement_type_must_be_listed_in_test_types(validate_mod, valid_intake, write_intake):
    data = copy.deepcopy(valid_intake)
    data["test_types"] = ["unit"]
    errors = validate_mod.validate(write_intake(data))
    assert any(e.startswith("REQ-02: type 'api' is not listed in test_types") for e in errors)


def test_api_requirement_needs_mode_and_matching_section(validate_mod, valid_intake, write_intake):
    data = copy.deepcopy(valid_intake)
    data["requirements"][1]["api_mode"] = "in_process"
    errors = validate_mod.validate(write_intake(data))
    assert "REQ-02: api_mode 'in_process' needs an 'api.in_process' section" in errors

    del data["requirements"][1]["api_mode"]
    errors = validate_mod.validate(write_intake(data))
    assert "REQ-02: api requirement needs api_mode 'in_process' or 'live'" in errors


def test_bearer_auth_needs_a_token_env_name(validate_mod, valid_intake, write_intake):
    data = copy.deepcopy(valid_intake)
    data["api"]["live"]["auth"] = "bearer_env"
    errors = validate_mod.validate(write_intake(data))
    assert "api.live.auth is 'bearer_env' but api.live.token_env is not set" in errors


@pytest.mark.parametrize(
    "value",
    [
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJhbGljZSJ9.signature",
        "Authorization: Bearer abcdefghijklmnop1234",
        "password: hunter2xyz",
        "AKIAABCDEFGHIJKLMNOP",
    ],
    ids=["jwt", "bearer-header", "password", "aws-key"],
)
def test_credential_looking_values_are_blocked(validate_mod, valid_intake, write_intake, value):
    data = copy.deepcopy(valid_intake)
    data["requirements"][0]["scenario"] = value
    errors = validate_mod.validate(write_intake(data))
    assert any("looks like a credential" in e for e in errors)


@pytest.mark.parametrize(
    "value",
    ["secret = MY_SECRET_ENV", "token is read from OKTA_TOKEN", "the password field is required"],
    ids=["env-var-name", "token-env", "prose"],
)
def test_env_var_names_and_prose_are_not_flagged_as_credentials(validate_mod, valid_intake, write_intake, value):
    data = copy.deepcopy(valid_intake)
    data["requirements"][0]["scenario"] = value
    assert validate_mod.validate(write_intake(data)) == []


def test_input_paths_must_exist(validate_mod, valid_intake, write_intake, repo):
    data = copy.deepcopy(valid_intake)
    data["paths"]["source_files"] = ["src/pkg/missing.py"]
    errors = validate_mod.validate(write_intake(data))
    assert f"paths.source_files[0]: {(repo / 'src/pkg/missing.py').resolve()} does not exist" in errors


def test_unreadable_json_is_blocked(validate_mod, repo):
    path = repo / "bad.json"
    path.write_text("{not json")
    errors = validate_mod.validate(path)
    assert len(errors) == 1 and errors[0].startswith("cannot read intake:")


def test_cli_exit_codes_and_json_output(validate_mod, valid_intake, write_intake, capsys):
    path = write_intake(valid_intake)
    assert validate_mod.main([str(path)]) == 0
    assert capsys.readouterr().out.strip() == "PASS"

    data = copy.deepcopy(valid_intake)
    data["environment"] = "staging"
    path = write_intake(data)
    assert validate_mod.main([str(path), "--json"]) == 2
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "BLOCKED"
    assert any("'staging' is not one of" in r for r in result["reasons"])
