"""Exceptions for the generic service-testing framework."""


class ServiceTargetNotConfigured(Exception):
    """Raised by ``resolve_target`` when no configuration source has a target.

    Framework code stays pure/unit-testable by raising here rather than
    calling ``pytest.skip`` directly — the pytest plugin's fixture is the
    only place this becomes a skip.
    """
