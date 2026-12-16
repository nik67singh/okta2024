
import json
import logging
import time

import requests


logger = logging.getLogger(__name__)

# Log a sample of the first N *successful* interactions (so the logs aren't
# flooded at high RPS), but always log every failure. The check-and-increment
# below is a plain int op with no I/O between the two lines, so gevent won't
# context-switch mid-update and the count stays tightly bounded to N.
LOG_FIRST_N_SUCCESS = 10
_success_logged = 0

def stress_send_query(client: requests.Session, config: dict, query: dict, _endpoint: str, spoofed_ip: str, metadata: dict) -> None:
    payload = {
        "message": query["query"],
        "metadata": metadata,
    }
    headers = {
        "accept": "application/json",
        "content-type": "application/json",
        **({"X-Forwarded-For": spoofed_ip} if spoofed_ip else {}),
    }

    ip_part = f"  X-Forwarded-For={spoofed_ip}" if spoofed_ip else ""
    logger.info("REQUEST  POST %s%s  body=%s", config["endpoints"]["thread"], ip_part, json.dumps(payload))

    with client.post(
        config["endpoints"]["thread"],
        json={},
        headers=headers,
        catch_response=True,
        name=config["endpoints"]["thread"],
    ) as response:
        if response.status_code != 201:
            logger.warning(
                "CREATE [%d] %.3fs%s  body=%s",
                response.status_code,
                response.elapsed.total_seconds(),
                ip_part,
                response.text[:500],
            )
            response.failure(f"HTTP {response.status_code}: {response.text[:200]}")
            return
        
        thread_data = response.json()
        thread_id = thread_data.get("thread_id")
        if not thread_id:
            response.failure("thread_id missing from 201 response")
            return
        response.success()

    logger.info("REQUEST  POST %s%s  body=%s", config["endpoints"]["stream"].format(thread_id=thread_id), ip_part, json.dumps(payload))

    with client.post(
        config["endpoints"]["stream"].format(thread_id=thread_id),
        json=payload,
        headers=headers,
        stream=True,
        name=config["endpoints"]["stream"],
        catch_response=True,
        timeout=120,
    ) as message_response:
        if message_response.status_code != 200:
            logger.warning(
                "RESPONSE [%d] %.3fs%s  body=%s",
                message_response.status_code,
                message_response.elapsed.total_seconds(),
                ip_part,
                message_response.text[:500],
            )
            message_response.failure(f"Request failed: {message_response.status_code}")
            return

        answer, _first_token_ts, saw_done, _last_data = _parse_sse_stream(message_response)

        # 200 with no in-band answer = run deferred to the background queue; not an error.
        if not answer:
            logger.warning("NO-ANSWER deferred/queued%s  done=%s", ip_part, saw_done)
            message_response.request_meta["name"] = f"{config['endpoints']['stream']} [deferred]"
            message_response.success()
            return

        # Validate response
        if len(answer) < 10:
            message_response.failure("Empty or too short response")
            return

        logger.info(
            "RESPONSE [%d] %.3fs%s  body=%s",
            message_response.status_code,
            message_response.elapsed.total_seconds(),
            ip_part,
            json.dumps(answer)[:500],
        )

        if any(phrase in answer.lower() for phrase in config["rate_limit_phrases"]):
            ip = f"  ip={spoofed_ip}" if spoofed_ip else ""
            logger.warning("RATE_LIMIT%s  text=%s", ip, answer[:200])
            message_response.failure(f"Rate limit detected: {answer[:200]}")
        else:
            message_response.success()

def rps_simple_send_query(client: requests.Session, config: dict, query: dict, collector, metadata: dict) -> None:
    payload = {
        "message": query["query"],
        "metadata": metadata,
    }
    headers = {
        "accept": "application/json",
        "content-type": "application/json",
    }

    with client.post(
        config["endpoints"]["thread"],
        json={},
        headers=headers,
        catch_response=True,
        name=config["endpoints"]["thread"],
    ) as create_response:
        success = create_response.status_code == 201
        if not success:
            create_response.failure(f"HTTP {create_response.status_code}")
        else:
            thread_data = create_response.json()
            thread_id = thread_data.get("thread_id")
            if not thread_id:
                success = False
                create_response.failure("thread_id missing from 201 response")
            else:
                create_response.success()

        collector.record(create_response.elapsed.total_seconds() * 1000, success)

    if not success:
        return

    with client.post(
        config["endpoints"]["stream"].format(thread_id=thread_id),
        json=payload,
        headers=headers,
        stream=True,
        name=config["endpoints"]["stream"],
        catch_response=True,
        timeout=120,
    ) as message_response:
        success = message_response.status_code == 200
        if not success:
            message_response.failure(f"HTTP {message_response.status_code}")
        else:
            message_response.success()

        collector.record(message_response.elapsed.total_seconds() * 1000, success)

def combined_send_query(client: requests.Session, config: dict, query: dict, logged: int, spoofed_ip: str, metadata: dict) -> None:
    global _success_logged

    payload = {
        "message": query["query"],
        "metadata": metadata,
    }
    headers = {
        "accept": "application/json",
        "content-type": "application/json",
        **({"X-Forwarded-For": spoofed_ip} if spoofed_ip else {}),
    }

    ip_part = f"  X-Forwarded-For={spoofed_ip}" if spoofed_ip else ""

    with client.post(
        config["endpoints"]["thread"],
        json={},
        headers=headers,
        catch_response=True,
        name=config["endpoints"]["thread"],
    ) as create_response:
        create_ms = create_response.elapsed.total_seconds() * 1000

        # Always log a create failure — never silently drop it.
        if create_response.status_code != 201:
            logger.warning(
                "CREATE FAIL [%d] %.0fms%s  body=%s",
                create_response.status_code, create_ms, ip_part, create_response.text[:500],
            )
            create_response.failure(f"HTTP {create_response.status_code}")
            create_response.request_meta["name"] = f"{config['endpoints']['thread']} [{create_response.status_code}]"
            return

        thread_data = create_response.json()
        thread_id = thread_data.get("thread_id")
        if not thread_id:
            logger.warning("CREATE FAIL [201] thread_id missing%s  body=%s", ip_part, create_response.text[:500])
            create_response.failure("thread_id missing from 201 response")
            create_response.request_meta["name"] = f"{config['endpoints']['thread']} [no-thread-id]"
            return
        create_response.success()

    stream_start = time.perf_counter()
    with client.post(
        config["endpoints"]["stream"].format(thread_id=thread_id),
        json=payload,
        headers=headers,
        stream=True,
        name=config["endpoints"]["stream"],
        catch_response=True,
        timeout=120,
    ) as message_response:
        elapsed_ms = message_response.elapsed.total_seconds() * 1000

        # Transport-level failure: never got a 200, so there is no SSE body to read.
        if message_response.status_code != 200:
            logger.warning(
                "STREAM FAIL [%d] %.0fms%s  body=%s",
                message_response.status_code, elapsed_ms, ip_part, message_response.text[:500],
            )
            message_response.failure(f"HTTP {message_response.status_code}")
            message_response.request_meta["name"] = f"{config['endpoints']['stream']} [{message_response.status_code}]"
            return

        # 200: consume the SSE stream so the run actually completes (an unread
        # stream lets the server cancel generation on disconnect) AND so agent-level
        # failures hidden inside a 200 response become visible failures.
        answer, first_token_ts, saw_done, last_data = _parse_sse_stream(message_response)

        # Time to first token: send → first streamed SSE event. Recorded as its own
        # Locust metric ("<stream> [ttft]") so it shows up per-stage alongside the
        # end-to-end latency. Fired whenever at least one token arrived, even if the
        # answer later fails validation (TTFT is about responsiveness, not correctness).
        if first_token_ts is not None:
            client.request_event.fire(
                request_type="TTFT",
                name=f"{config['endpoints']['stream']} [ttft]",
                response_time=(first_token_ts - stream_start) * 1000.0,
                response_length=0,
                context={},
                exception=None,
            )

        # Total completion time: send → last streamed SSE event (the full answer finished
        # streaming). Fired as its own Locust metric ("<stream> [complete]") so the per-stage
        # table can show end-to-end streaming time alongside TTFB (the 200 response) and TTFT.
        # Unlike the 200 latency (which for a stream=True request stops at the response
        # headers), this spans the entire stream read.
        client.request_event.fire(
            request_type="COMPLETE",
            name=f"{config['endpoints']['stream']} [complete]",
            response_time=(time.perf_counter() - stream_start) * 1000.0,
            response_length=0,
            context={},
            exception=None,
        )

        # 200 OK but NO assistant answer in-band — only thinking/UI/state frames.
        # The run was accepted and DEFERRED to the background queue; its answer is
        # produced asynchronously off the run-queue, not on this stream. This is NOT
        # an error (transport succeeded, run queued) — bucket it separately as
        # "[deferred]" so its rate vs RPS is an early queue-pressure signal.
        # The authoritative completion metric is server-side run_queue_wait_ms.
        if not answer:
            logger.warning(
                "NO-ANSWER deferred/queued [200] %.0fms%s  done=%s  body=%s",
                elapsed_ms, ip_part, saw_done, json.dumps(last_data)[:800],
            )
            message_response.request_meta["name"] = f"{config['endpoints']['stream']} [deferred]"
            message_response.success()
            return

        # A real answer arrived but is empty/too short — genuine bad response.
        if len(answer) < 10:
            logger.warning(
                "EMPTY/SHORT [200] %.0fms%s  body=%s",
                elapsed_ms, ip_part, json.dumps(last_data)[:800],
            )
            message_response.failure("Empty or too short response")
            message_response.request_meta["name"] = f"{config['endpoints']['stream']} [empty]"
            return

        if any(phrase in answer.lower() for phrase in config["rate_limit_phrases"]):
            logger.warning("RATE_LIMIT%s  text=%s", ip_part, answer[:200])
            message_response.failure(f"Rate limit detected: {answer[:200]}")
            message_response.request_meta["name"] = f"{config['endpoints']['stream']} [rate_limit]"
            return

        message_response.success()

        # Sample-log the first N successes only (bounded check-and-increment).
        if _success_logged < LOG_FIRST_N_SUCCESS:
            _success_logged += 1
            logger.info(
                "OK #%d  create[201] %.0fms  stream[200] %.0fms%s  answer=%s",
                _success_logged, create_ms, elapsed_ms, ip_part, json.dumps(answer)[:500],
            )

# Current framework looks up `send_query`; keep the old name working too.
send_query = combined_send_query


def _extract_answer(data: dict) -> str | None:
    """Pull the assistant answer out of one SSE frame, tolerating both shapes:
    a top-level ``final_answer`` string, or the last assistant message in a
    ``messages`` state snapshot. Returns ``None`` when the frame carries no
    answer (e.g. a thinking-steps / UI-only frame)."""
    fa = data.get("final_answer")
    if isinstance(fa, str) and fa.strip():
        return fa
    msgs = data.get("messages")
    if isinstance(msgs, list):
        for m in reversed(msgs):
            if (isinstance(m, dict)
                    and m.get("type") in ("ai", "assistant")
                    and isinstance(m.get("content"), str)
                    and m["content"].strip()):
                return m["content"]
    return None


def _parse_sse_stream(response: requests.Response) -> tuple[str | None, float | None, bool, dict]:
    """Drain the SSE stream and extract the assistant answer.

    Returns ``(answer, first_token_ts, saw_done, last_data)``:
      * ``answer``         — the assistant answer if one appeared in ANY frame
        (top-level ``final_answer`` preferred, else the last assistant
        ``messages`` entry). ``None`` when the stream only ever carried
        thinking/UI/state frames — i.e. the run was accepted but deferred to the
        background queue and produced no in-band answer.
      * ``first_token_ts`` — perf_counter at the first ``data:`` frame (for TTFT).
      * ``saw_done``       — True if an ``event: done`` / ``[DONE]`` terminator was seen.
      * ``last_data``      — the last dict frame (for diagnostics/logging).

    ``answer`` is only updated when a frame actually yields one, so a trailing
    thinking/UI frame can no longer clobber a real answer captured earlier.
    """
    answer: str | None = None
    last_data: dict = {}
    first_token_ts: float | None = None
    saw_done = False
    for raw in response.iter_lines(decode_unicode=True):
        if not raw:
            continue
        line = raw.strip()
        if line.startswith("event:"):
            if "done" in line:            # honor the terminator (previously dead code)
                saw_done = True
                break
            continue
        if not line.startswith("data: "):
            continue
        payload = line[6:]
        if payload.strip() in ("[DONE]", ""):
            saw_done = True
            continue
        if first_token_ts is None:
            first_token_ts = time.perf_counter()
        try:
            data = json.loads(payload)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(data, dict):
            last_data = data
            cand = _extract_answer(data)
            if cand:                      # keep it — don't let a later thinking frame erase it
                answer = cand
    return answer, first_token_ts, saw_done, last_data
