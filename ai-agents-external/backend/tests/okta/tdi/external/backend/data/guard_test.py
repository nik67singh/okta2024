import pytest

from langchain_core.messages import AIMessageChunk

from okta.tdi.external.backend.data.guard import sanitize_content, blocking_mask_pii, pii_guarded_stream
from okta.tdi.external.common.env import Env


@pytest.fixture(scope="module", autouse=True)
def setup():
    Env.set_current(default_env={
        "pii_allow_list": "Okta,Okta Group Directory,Okta Identity Engine,Workforce Identity Cloud,Admin Console,System Log,Active Directory,Universal Directory,Single Sign-On,Multi-Factor Authentication,Customer Identity Cloud,Auth0,Okta Access Gateway,SAML"
    })
    yield


@pytest.fixture
def restore_env():
    saved = Env._Env__singleton
    yield
    Env._Env__singleton = saved


async def _collect(stream):
    return [chunk async for chunk in stream]


async def _single_chunk_stream(text, last=True):
    yield AIMessageChunk(content=text, chunk_position="last" if last else None)


def test_masks_jwt_token():
    token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"
    result = blocking_mask_pii(f"Token: {token}", direction="in")
    assert token not in result


def test_preserves_non_pii_content():
    text = "How do I reset my password in the admin console?"
    assert blocking_mask_pii(text) == text


def test_masks_multiple_entities_in_one_string():
    result = blocking_mask_pii("sk_12345678901234567890 sk_09876543210987654321", direction="in")
    assert "sk_12345678901234567890" not in result
    assert "sk_09876543210987654321" not in result


# --- pii_guarded_stream tests ---

@pytest.mark.asyncio
async def test_stream_invokes_guardrail_when_enabled(restore_env, monkeypatch):
    Env.set_current(default_env={"guardrails_enabled": "true", "bedrock_guardrail_id": "guardrail-dev"})

    async def mock_mask_pii(text, direction="in", extra_allow=None):  # noqa: ARG001
        return text

    guardrail_calls = []

    async def mock_apply_guardrail(text, is_input=False):
        guardrail_calls.append(text)
        return {"text": f"[guarded]{text}", "is_blocked": False}

    monkeypatch.setattr("okta.tdi.external.backend.data.guard.mask_pii", mock_mask_pii)
    monkeypatch.setattr("okta.tdi.external.backend.data.guard.apply_guardrail", mock_apply_guardrail)

    chunks = await _collect(pii_guarded_stream(_single_chunk_stream("Hello world.")))

    assert guardrail_calls == ["Hello world."]
    assert chunks[0].content == "[guarded]Hello world."


@pytest.mark.asyncio
async def test_stream_passthrough_when_guardrails_disabled(restore_env, monkeypatch):
    Env.set_current(default_env={"guardrails_enabled": "false"})

    guardrail_calls = []

    async def mock_apply_guardrail(text, source="OUTPUT"):
        guardrail_calls.append(text)
        return text

    monkeypatch.setattr("okta.tdi.external.backend.data.guard.apply_guardrail", mock_apply_guardrail)

    chunks = await _collect(pii_guarded_stream(_single_chunk_stream("Hello world.")))

    assert guardrail_calls == []
    assert chunks[0].content == "Hello world."


@pytest.mark.asyncio
async def test_stream_passthrough_when_guardrail_id_missing(restore_env, monkeypatch):
    Env.set_current(default_env={"guardrails_enabled": "true"})  # no bedrock_guardrail_id

    async def mock_mask_pii(text, direction="in", extra_allow=None):  # noqa: ARG001
        return text

    async def mock_bedrock_runtime_call(*args, **kwargs):
        raise AssertionError("bedrock_runtime should not be called when guardrail ID is missing")

    monkeypatch.setattr("okta.tdi.external.backend.data.guard.mask_pii", mock_mask_pii)
    monkeypatch.setattr("okta.tdi.external.common.aws.bedrock.bedrock_runtime", mock_bedrock_runtime_call)

    chunks = await _collect(pii_guarded_stream(_single_chunk_stream("Hello world.")))

    assert chunks[0].content == "Hello world."


def test_sanitize_content():
    assert sanitize_content("This is a test of sso, saml, and mfa.") == "This is a test of SSO, SAML, and MFA."
    assert sanitize_content("This is a test of sssooo, ssaaammlll, and mmmfffaaa.") == "This is a test of SSSOOO, SSAAAMMLLL, and MMMFFFAAA."
    assert sanitize_content("SSO should not change, nor should\n MFA \nor SAML.") == "SSO should not change, nor should\n MFA \nor SAML."
    assert sanitize_content("This is a test of sso and mfa\n, but not saml.") == "This is a test of SSO and MFA\n, but not SAML."
    assert sanitize_content("Here is a new word ssomfasaml") == "Here is a new word ssomfasaml"
    assert sanitize_content("No keywords here.") == "No keywords here."
