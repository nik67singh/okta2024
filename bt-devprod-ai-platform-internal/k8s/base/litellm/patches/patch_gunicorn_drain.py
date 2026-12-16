"""Enforce drain and HTTP keep-alive policy on LiteLLM's custom loader."""

import functools
import os

from _patchlib import log

GRACEFUL_TIMEOUT = 1950
# Envoy retires idle connections at 60s in destinationrule-litellm.yaml.
# Keep the application open longer so the proxy closes pooled sockets first.
KEEPALIVE_TIMEOUT = 75


def apply(worker_patches):
    import gunicorn.app.base
    from litellm.proxy.proxy_cli import ProxyInitializationHelpers

    runner = ProxyInitializationHelpers._run_gunicorn_server
    if getattr(runner, "_okta_drain", False):
        return
    original_loader = gunicorn.app.base.BaseApplication.do_load_config

    @functools.wraps(runner)
    def run(*args, **kwargs):
        installed = False

        def load(application):
            nonlocal installed
            original_loader(application)
            # Do not change unrelated Gunicorn applications in the same process.
            if (
                application.__class__.__qualname__
                != runner.__qualname__ + ".<locals>.StandaloneApplication"
            ):
                raise RuntimeError(
                    "Unexpected LiteLLM Gunicorn application; refusing unsafe drain"
                )
            application.cfg.set("graceful_timeout", GRACEFUL_TIMEOUT)
            application.cfg.set("keepalive", KEEPALIVE_TIMEOUT)
            previous = application.cfg.post_fork

            def post_fork(server, worker):
                previous(server, worker)
                worker_patches()
                if server.cfg.graceful_timeout != GRACEFUL_TIMEOUT:
                    raise RuntimeError(
                        "LiteLLM graceful_timeout changed after configuration"
                    )
                if server.cfg.keepalive != KEEPALIVE_TIMEOUT:
                    raise RuntimeError("LiteLLM keepalive changed after configuration")
                log(
                    f"drain_policy pid={os.getpid()} graceful_timeout={server.cfg.graceful_timeout} "
                    f"keepalive={server.cfg.keepalive}"
                )

            application.cfg.set("post_fork", post_fork)
            installed = True
            log(
                f"drain_policy master_pid={os.getpid()} graceful_timeout={application.cfg.graceful_timeout} "
                f"keepalive={application.cfg.keepalive}"
            )

        gunicorn.app.base.BaseApplication.do_load_config = load
        try:
            result = runner(*args, **kwargs)
            if not installed:
                raise RuntimeError(
                    "LiteLLM Gunicorn loader changed; drain policy was not installed"
                )
            return result
        finally:
            gunicorn.app.base.BaseApplication.do_load_config = original_loader

    # Guard the loader shape before starting a server; do not fail only at exit.
    if "StandaloneApplication" not in runner.__code__.co_consts and not any(
        getattr(constant, "co_name", None) == "StandaloneApplication"
        for constant in runner.__code__.co_consts
    ):
        raise RuntimeError("Unsupported LiteLLM Gunicorn runner")
    run._okta_drain = True
    ProxyInitializationHelpers._run_gunicorn_server = staticmethod(run)
