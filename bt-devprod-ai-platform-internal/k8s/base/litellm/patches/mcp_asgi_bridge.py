"""MCP bridge whose producer completion never competes for body queue capacity."""

import asyncio
import contextlib

import anyio
from starlette.exceptions import HTTPException
from starlette.responses import StreamingResponse

HEADER_TIMEOUT = 30
CLOSE_TIMEOUT = 5
QUEUE_SIZE = 1024


async def stream_response(handle_fn, scope, receive):
    headers = asyncio.get_running_loop().create_future()
    queue = asyncio.Queue(maxsize=QUEUE_SIZE)
    completed = asyncio.Event()
    terminal = False
    failure = None
    closed = False

    async def send(message):
        nonlocal terminal
        if message["type"] == "http.response.start":
            if headers.done():
                raise RuntimeError("MCP handler sent duplicate response headers")
            headers.set_result((message["status"], message.get("headers", [])))
        elif message["type"] == "http.response.body":
            if terminal:
                raise RuntimeError("MCP handler sent data after terminal frame")
            if message.get("body"):
                await queue.put(message["body"])
            terminal = not message.get("more_body", False)

    async def produce():
        nonlocal failure
        try:
            await handle_fn(scope, receive, send)
            if not terminal:
                failure = RuntimeError("MCP handler returned without terminal frame")
        except BaseException as error:
            # Retain the exception independently of a possibly full queue.
            failure = error
        finally:
            completed.set()

    producer = asyncio.create_task(produce(), name="mcp_asgi_producer")
    finished = asyncio.create_task(completed.wait(), name="mcp_asgi_completion")

    async def close():
        nonlocal closed
        if closed:
            return
        closed = True
        # StreamingResponse disconnect cleanup runs inside a cancelled AnyIO scope.
        with anyio.CancelScope(shield=True):
            producer.cancel()
            finished.cancel()
            _, pending = await asyncio.wait({producer, finished}, timeout=CLOSE_TIMEOUT)
            if pending:
                raise TimeoutError("MCP bridge producer cleanup exceeded deadline")

    class BridgeResponse(StreamingResponse):
        async def __call__(self, scope, receive, send):
            try:
                await super().__call__(scope, receive, send)
            finally:
                # Header send failures can leave the body generator unstarted.
                await close()

    try:
        ready, _ = await asyncio.wait(
            {headers, producer},
            timeout=HEADER_TIMEOUT,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if headers not in ready:
            if producer.done():
                if failure is not None:
                    raise failure
                raise RuntimeError("MCP handler returned without headers")
            raise HTTPException(504, "MCP handler did not respond in time")
        status, raw_headers = headers.result()
    except BaseException:
        await close()
        raise

    async def body():
        try:
            while True:
                if not queue.empty():
                    yield queue.get_nowait()
                    continue
                if completed.is_set():
                    if failure is not None:
                        raise failure
                    return
                item = asyncio.create_task(queue.get())
                try:
                    ready, _ = await asyncio.wait(
                        {item, finished}, return_when=asyncio.FIRST_COMPLETED
                    )
                    if item in ready:
                        yield item.result()
                finally:
                    if not item.done():
                        item.cancel()
                        with contextlib.suppress(asyncio.CancelledError):
                            await item
        finally:
            await close()

    response = BridgeResponse(body(), status_code=status)
    response.raw_headers = raw_headers
    return response
