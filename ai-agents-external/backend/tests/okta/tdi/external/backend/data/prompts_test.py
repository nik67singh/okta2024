import asyncio
import os

from okta.tdi.external.backend.data.prompts import FilePromptStorage


def test_bad_escape():
    prompt_storage = FilePromptStorage(
        os.path.join(os.getenv("TEST_BACKEND_SOURCES", "backend"), "resources/prompts")
    )
    prompt = asyncio.run(prompt_storage.load_prompt(
        "chat", "question",
        question="Question?",
        chat_history="History",
        length=30,
        language="English",
        personalized_context="",
        non_authenticated_behavior="",
        tone_instruction="Always say hello.\nNever say goodbye.",
        kb_context="Show VPN connection lineX\nlineY information c:\\\\program files \x80 regardless of the browser\'s client IP address."
    ))
    # check that the prompt template has no escaped line separators
    assert "lineX" in prompt
    assert "lineY" in prompt
    lines = prompt.split("\n")
    for line in lines:
        assert "lineX" not in line or "lineY" not in line
        assert "lineX" not in line or line.endswith("lineX")
        assert "lineY" not in line or line.startswith("lineY")


def test_recursive_variable():
    prompt_storage = FilePromptStorage(
        os.path.join(os.getenv("TEST_BACKEND_SOURCES", "backend"), "resources/prompts")
    )
    # should not fail
    asyncio.run(prompt_storage.load_prompt(
        "chat", "question",
        question="My question is {{question}}",
        chat_history="History",
        length=30,
        language="English",
        personalized_context="",
        non_authenticated_behavior="",
        tone_instruction="Always say hello.\nNever say goodbye.",
        kb_context="{{url}}"
    ))
    assert True


def test_missing_variable():
    prompt_storage = FilePromptStorage(
        os.path.join(os.getenv("TEST_BACKEND_SOURCES", "backend"), "resources/prompts")
    )
    try:
        # should fail
        asyncio.run(prompt_storage.load_prompt(
            "chat", "question",
            chat_history="History",
            length=30,
            language="English",
            personalized_context="",
            tone_instruction="Always say hello.\nNever say goodbye.",
            kb_context="{{url}}"
        ))
        assert False
    except Exception:
        assert True
