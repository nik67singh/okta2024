"""Logging wiring that has to happen after ``observability.configure_logging``."""

import logging  # noqa: TID251 -- uvicorn registers stdlib loggers; get_logger() cannot reach them

_UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")


def route_uvicorn_logs_through_root() -> None:
    """Send uvicorn's records through the root logger's structlog JSON pipeline.

    Uvicorn installs its own plain-text handlers with ``propagate=False`` before the app
    module is imported, so without this its startup, error and access lines reach stdout
    as text that Splunk cannot parse into fields. Clearing the handlers and restoring
    propagation makes them ordinary JSON log lines like everything else.
    """
    for name in _UVICORN_LOGGERS:
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
