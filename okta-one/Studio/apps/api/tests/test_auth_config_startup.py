import pytest

from config import validate_authentication_configuration


VALID_ISSUER = "https://example.okta.com/oauth2/default"


@pytest.mark.parametrize("environment", ["dev", "uat", "prod"])
def test_deployed_environments_accept_complete_auth_config(environment):
    validate_authentication_configuration(
        environment=environment,
        use_local_db=False,
        issuer=VALID_ISSUER,
        audience="studio-client",
    )


@pytest.mark.parametrize(
    ("issuer", "audience", "missing_name"),
    [
        ("", "studio-client", "OKTA_ISSUER"),
        ("   ", "studio-client", "OKTA_ISSUER"),
        (VALID_ISSUER, "", "OKTA_AUDIENCE"),
        (VALID_ISSUER, "   ", "OKTA_AUDIENCE"),
    ],
)
def test_deployed_environment_rejects_missing_required_config(
    issuer, audience, missing_name
):
    with pytest.raises(RuntimeError, match=missing_name):
        validate_authentication_configuration(
            environment="prod",
            use_local_db=False,
            issuer=issuer,
            audience=audience,
        )


@pytest.mark.parametrize("environment,use_local_db", [("test", False), ("dev", True)])
def test_non_deployed_runtime_allows_local_auth_config(environment, use_local_db):
    validate_authentication_configuration(
        environment=environment,
        use_local_db=use_local_db,
        issuer="",
        audience="",
    )


@pytest.mark.parametrize(
    "issuer",
    [
        "http://example.okta.com",
        "not-a-url",
        "https://example.okta.com?tenant=studio",
        "https://example.okta.com#studio",
    ],
)
def test_deployed_environment_requires_https_issuer(issuer):
    with pytest.raises(RuntimeError, match="OKTA_ISSUER must be a valid HTTPS URL"):
        validate_authentication_configuration(
            environment="uat",
            use_local_db=False,
            issuer=issuer,
            audience="studio-client",
        )
