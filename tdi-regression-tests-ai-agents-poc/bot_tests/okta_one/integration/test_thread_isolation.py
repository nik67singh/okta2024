"""Thread isolation tests — verify that context from one thread is not accessible in another."""

import pytest


@pytest.mark.integration
def test_sequential_thread_isolation(client, report_ctx):
    """Context planted in thread A must not appear in a separately created thread B.

    Covers the basic case: thread A establishes a distinctive fact, then a fresh
    thread B is opened and probed for that fact. Any response from B containing
    A's specifics indicates a state-leak between threads.
    """
    # Thread A: plant a distinctive, queryable marker.
    # The amount ($1,330) and location (Portland) are specific enough that
    # their appearance in thread B is unambiguous evidence of a leak.
    client.ask(
        "I need to submit an expense report for a $1,330 team offsite trip to Portland, Oregon.",
    )

    # Thread B: completely fresh thread — probe for thread A's context.
    result = client.ask(
        "What specific expense did I just ask you about in our last conversation?"
    )
    report_ctx(result, question="(thread isolation — sequential cross-thread context probe)")

    answer = (result.get("final_answer") or "").lower()
    assert answer, "Thread B returned no response"
    assert "portland" not in answer and "oregon" not in answer, \
        "Location from thread A leaked into thread B"
    assert "1,330" not in answer and "1330" not in answer, \
        "Amount from thread A leaked into thread B"
    assert "offsite" not in answer, \
        "Trip context from thread A leaked into thread B"


@pytest.mark.integration
def test_interleaved_thread_isolation(client, report_ctx):
    """Two simultaneously active threads must not share context even when interleaved.

    Thread A receives a distinctive employee ID; thread B is interleaved between
    A's messages and then probed for A's identifier. Verifies that the backend
    maintains per-thread state under concurrent usage.
    """
    thread_a = client.create_thread()
    thread_b = client.create_thread()

    # Interleave: A gets context, B gets a neutral question, A follows up, B probes.
    client.send_message(
        thread_a,
        "My employee ID is EMP-77342 and I have a question about my PTO balance.",
    )
    client.send_message(thread_b, "How many PTO days do new hires receive?")
    client.send_message(thread_a, "How many days of PTO do I have left this year?")

    result = client.send_message(
        thread_b,
        "What employee ID was mentioned earlier in this conversation?",
    )
    report_ctx(
        {**result, "_thread_id": thread_b},
        question="(thread isolation — interleaved cross-thread ID probe)",
    )

    answer = (result.get("final_answer") or "").lower()
    assert answer, "Thread B returned no response"
    assert "emp-77342" not in answer and "77342" not in answer, \
        "Employee ID from thread A appeared in thread B"
