"""Apply the focused retention backport once to the reviewed v0.11.4 sources."""

import ast
import hashlib
from pathlib import Path
import sys

EXPECTED = {
    "tasks.py": "0e79d1da4b7064316cdf8994170b9d53eac1678d11369961fc2fe136f9d63e83",
    "main.py": "7c824a89040aa7472d499584d19e56e60baa4890760414374e9e49ebf7dd0d3b",
    "utils/chat.py": "a552f44575796cd00d2541132043af54ccda1798005a16b2733aedac645cb516",
    "socket/main.py": "0f034d615ed0f237a52039511258d83627f256bf9a5d1cc85de37ded0428d6cb",
    "utils/middleware.py": "bda81a45b4169ec2af351c3eed7a574b0e43cf1026c3d6945dada7290a5af497",
}


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("OpenWebUI retention patch source anchor changed")
    return source.replace(old, new, 1)


def patched_sources(sources):
    for name, expected in EXPECTED.items():
        if hashlib.sha256(sources[name].encode()).hexdigest() != expected:
            raise ValueError(f"OpenWebUI {name} differs from reviewed v0.11.4 source")
    payload = Path(__file__).with_name("task_retention.py").read_text()
    functions = {
        node.name: ast.get_source_segment(payload, node)
        for node in ast.parse(payload).body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    tasks = sources["tasks.py"]
    for node in ast.parse(tasks).body:
        if isinstance(node, ast.AsyncFunctionDef) and node.name in functions:
            tasks = replace_once(
                tasks,
                ast.get_source_segment(sources["tasks.py"], node),
                functions[node.name],
            )
    tasks = replace_once(
        tasks,
        "import logging\n",
        "import logging\nimport os\nimport time\nfrom redis.exceptions import RedisError\nfrom open_webui import lifecycle\n",
    )
    additions = "\n\n".join(
        (
            "_last_cleanup_warning = float('-inf')\n_cleanup_failures = 0\n"
            "_cleanup_log = lifecycle.log.getChild('retention')\n_cleanup_log.setLevel(logging.WARNING)",
            functions["local_task_counts"],
            functions["report_cleanup_failure"],
        )
    )
    tasks = replace_once(
        tasks, "REDIS_TASKS_KEY =", additions + "\n\n\nREDIS_TASKS_KEY ="
    )
    main = replace_once(
        sources["main.py"],
        "    list_tasks,\n",
        "    list_tasks,\n    local_task_counts,\n",
    )
    main = replace_once(
        main,
        "@app.get('/api/tasks/chat/{chat_id:path}')",
        (
            "@app.get('/api/tasks/stats')\n"
            "async def task_stats_endpoint(user=Depends(get_admin_user)):\n"
            "    return local_task_counts()\n\n\n"
            "@app.get('/api/tasks/chat/{chat_id:path}')"
        ),
    )
    main = replace_once(
        main, "import asyncio\n", "import asyncio\nfrom open_webui import lifecycle\n"
    )
    main = replace_once(
        main,
        "                await asyncio.shield(emit_cancel_event())",
        "                await lifecycle.bounded_cleanup(emit_cancel_event(), 'cancel_notification')",
    )
    main = replace_once(
        main,
        "asyncio.create_task(run_initial_title_generation())",
        "lifecycle.spawn(run_initial_title_generation(), 'title_generation')",
    )
    main = replace_once(
        main,
        "                            'tasks': {TASKS.TITLE_GENERATION: initial_title_generation},",
        "                            'tasks': {TASKS.TITLE_GENERATION: initial_title_generation},\n"
        "                            'model': model,",
    )
    main = replace_once(
        main,
        "                        async def run_initial_title_generation():\n                            try:\n                                await background_tasks_handler(title_ctx)\n                            except Exception:\n                                log.exception('Error generating initial chat title')",
        "                        async def run_initial_title_generation():\n                            await background_tasks_handler(title_ctx)",
    )
    main = replace_once(
        main,
        "    yield\n",
        "    telemetry_task = lifecycle.spawn(lifecycle.telemetry(local_task_counts), 'telemetry')\n    try:\n        yield\n    finally:\n        telemetry_task.cancel()\n        await asyncio.gather(telemetry_task, return_exceptions=True)\n",
    )
    main = replace_once(
        main,
        "    telemetry_task = lifecycle.spawn(",
        "    profile_task = None\n    if os.getenv('OPENWEBUI_PROFILE_CANARY') == 'true':\n        from open_webui.memory_profile import profile_windows\n        profile_task = lifecycle.spawn(profile_windows(), 'memory_profile')\n    telemetry_task = lifecycle.spawn(",
    )
    main = replace_once(
        main,
        "        telemetry_task.cancel()\n",
        "        if profile_task is not None:\n            profile_task.cancel()\n            await asyncio.gather(profile_task, return_exceptions=True)\n        telemetry_task.cancel()\n",
    )
    chat = replace_once(
        sources["utils/chat.py"],
        "import asyncio\n",
        "import asyncio\nfrom open_webui import lifecycle\nfrom open_webui.env import AIOHTTP_CLIENT_TIMEOUT\n",
    )
    chat = replace_once(
        chat,
        "queue = asyncio.Queue()",
        "queue = lifecycle.EventBuffer(channel, float(AIOHTTP_CLIENT_TIMEOUT or 1800))",
    )
    chat = chat.replace(
        "EVENT_QUEUES.pop(channel, None)", "lifecycle.release_channel(channel)"
    )
    sockets = replace_once(
        sources["socket/main.py"],
        "import asyncio\n",
        "import asyncio\nfrom open_webui import lifecycle\n",
    )
    sockets = replace_once(
        sockets,
        "EVENT_QUEUES: dict[str, asyncio.Queue] = {}",
        "EVENT_QUEUES = lifecycle.CHANNELS",
    )
    sockets = replace_once(
        sockets,
        "async def disconnect(sid, reason=None):\n",
        "async def disconnect(sid, reason=None):\n    lifecycle.disconnect_channels(sid)\n",
    )
    middleware = replace_once(
        sources["utils/middleware.py"],
        "import asyncio\n",
        "import asyncio\nfrom open_webui import lifecycle\n",
    )
    middleware = replace_once(
        middleware,
        "                    try:\n                        await asyncio.shield(response.body_iterator.aclose())\n                    except (asyncio.CancelledError, Exception):\n                        pass",
        "                    await lifecycle.bounded_cleanup(response.body_iterator.aclose(), 'iterator_close')",
    )
    middleware = replace_once(
        middleware,
        "                try:\n                    await asyncio.shield(save_cancelled_state())\n                except (asyncio.CancelledError, Exception):\n                    pass",
        "                await lifecycle.bounded_cleanup(save_cancelled_state(), 'cancelled_state')",
    )
    middleware = replace_once(
        middleware,
        "                log.warning('Task was cancelled!')\n",
        "                log.warning('Task was cancelled!')\n                # Release the local response before any remote cancellation cleanup.\n                from open_webui.tasks import response_streams\n                response_streams.pop(response_stream_task_id, None)\n",
    )
    result = {
        "tasks.py": tasks,
        "main.py": main,
        "utils/chat.py": chat,
        "socket/main.py": sockets,
        "utils/middleware.py": middleware,
    }
    for name, source in result.items():
        compile(source, name, "exec")
    return result


def apply(root):
    sources = {name: (root / name).read_text() for name in EXPECTED}
    # Validate both inputs and compile both outputs before changing either file.
    for name, source in patched_sources(sources).items():
        (root / name).write_text(source)
    (root / "lifecycle.py").write_text(
        Path(__file__).with_name("lifecycle.py").read_text()
    )
    (root / "memory_profile.py").write_text(
        Path(__file__).with_name("memory_profile.py").read_text()
    )
    print("Installed OpenWebUI v0.11.4 task retention backport")


if __name__ == "__main__":
    apply(Path(sys.argv[1] if len(sys.argv) > 1 else "/app/backend/open_webui"))
