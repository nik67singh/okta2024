"""Tests for the shared observability library."""

from __future__ import annotations

import json
import logging
from io import StringIO

import pytest
import structlog

from observability import (
    CLIENT_HEADER,
    CLIENT_SLACK,
    CLIENTS,
    DEFAULT_CLIENT,
    DEFAULT_TRAFFIC,
    TRAFFIC_HEADER,
    TRAFFIC_TYPES,
    bind_context,
    clear_context,
    configure_logging,
    emit_counter,
    emit_metric,
    ensure_request_context,
    flush_debug_buffer,
    get_diagnostic_buffer,
    normalize_client,
    normalize_traffic,
    refresh_env_secrets,
    set_request_context,
    set_skill_context,
)
from observability import logging_config
from observability.logging_config import DiagnosticBufferHandler


class TestConfigureLogging:
    """Verify configure_logging sets up structlog correctly."""

    def setup_method(self) -> None:
        # Reset structlog between tests
        structlog.reset_defaults()
        root = logging.getLogger()
        root.handlers = []

    def test_configure_produces_json_output(self) -> None:
        configure_logging(
            service_name="test-svc",
            environment="test",
            product="test-product",
            log_json=True,
            log_level="DEBUG",
        )
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(logging.getLogger().handlers[0].formatter)
        logging.getLogger().addHandler(handler)

        logger = structlog.get_logger("test")
        logger.info("hello", foo="bar")

        output = stream.getvalue()
        record = json.loads(output.strip())
        assert record["message"] == "hello"
        assert record["foo"] == "bar"
        assert record["product"] == "test-product"
        assert record["service"] == "test-svc"
        assert record["environment"] == "test"

    def test_configure_attaches_diagnostic_buffer(self) -> None:
        configure_logging(
            service_name="test-svc",
            environment="test",
            product="test-product",
            log_json=True,
            log_level="DEBUG",
        )
        root = logging.getLogger()
        buffer_handlers = [h for h in root.handlers if isinstance(h, DiagnosticBufferHandler)]
        assert len(buffer_handlers) == 1

    def test_noisy_loggers_silenced(self) -> None:
        configure_logging(
            service_name="test-svc",
            environment="test",
            product="test-product",
            log_json=True,
            log_level="DEBUG",
        )
        boto_logger = logging.getLogger("botocore")
        assert boto_logger.level >= logging.WARNING


class TestContext:
    """Verify context propagation via structlog.contextvars."""

    def setup_method(self) -> None:
        clear_context()

    def teardown_method(self) -> None:
        clear_context()

    def test_set_request_context_binds_vars(self) -> None:
        set_request_context(user_id="u-1", session_id="s-1")
        ctx = structlog.contextvars.get_contextvars()
        assert ctx["user_id"] == "u-1"
        assert ctx["session_id"] == "s-1"

    def test_set_request_context_binds_run_id(self) -> None:
        set_request_context(user_id="u-1", thread_id="t-1", run_id="r-abc123")
        ctx = structlog.contextvars.get_contextvars()
        assert ctx["run_id"] == "r-abc123"
        assert ctx["thread_id"] == "t-1"

    def test_set_request_context_skips_empty_run_id(self) -> None:
        set_request_context(user_id="u-1", run_id="")
        ctx = structlog.contextvars.get_contextvars()
        assert "run_id" not in ctx

    def test_set_skill_context_binds_vars(self) -> None:
        set_skill_context(skill_name="search", skill_id="s-1")
        ctx = structlog.contextvars.get_contextvars()
        assert ctx["skill_name"] == "search"
        assert ctx["skill_id"] == "s-1"

    def test_set_skill_context_binds_system_prompt_name(self) -> None:
        set_skill_context(skill_name="expense-bot", system_prompt_name="expense-bot-system-prompt")
        ctx = structlog.contextvars.get_contextvars()
        assert ctx["system_prompt_name"] == "expense-bot-system-prompt"

    def test_set_request_context_clears_system_prompt_name(self) -> None:
        set_skill_context(skill_name="search", system_prompt_name="search-prompt")
        set_request_context(user_id="u-2")
        ctx = structlog.contextvars.get_contextvars()
        assert "skill_name" not in ctx
        assert "system_prompt_name" not in ctx
        assert ctx["user_id"] == "u-2"

    def test_set_request_context_clears_skill_keys(self) -> None:
        set_skill_context(skill_name="search")
        set_request_context(user_id="u-2")
        ctx = structlog.contextvars.get_contextvars()
        assert "skill_name" not in ctx
        assert ctx["user_id"] == "u-2"

    def test_bind_context_adds_arbitrary_keys(self) -> None:
        bind_context(custom_key="val")
        ctx = structlog.contextvars.get_contextvars()
        assert ctx["custom_key"] == "val"


class TestClientTrafficContext:
    """Verify ``client`` / ``traffic_type`` context binding."""

    def setup_method(self) -> None:
        clear_context()

    def teardown_method(self) -> None:
        clear_context()

    def test_set_request_context_binds_client_and_traffic(self) -> None:
        set_request_context(user_id="u-1", client="studio-web", traffic_type="eval_runs")
        ctx = structlog.contextvars.get_contextvars()
        assert ctx["client"] == "studio-web"
        assert ctx["traffic_type"] == "eval_runs"

    def test_set_request_context_skips_empty_client_and_traffic(self) -> None:
        set_request_context(user_id="u-1", client="", traffic_type=None)
        ctx = structlog.contextvars.get_contextvars()
        assert "client" not in ctx
        assert "traffic_type" not in ctx

    def test_set_request_context_keeps_existing_tags_when_not_passed(self) -> None:
        bind_context(client="okta-one-cli", traffic_type="organic_testers")
        set_request_context(user_id="u-2")
        ctx = structlog.contextvars.get_contextvars()
        assert ctx["client"] == "okta-one-cli"
        assert ctx["traffic_type"] == "organic_testers"

    def test_ensure_request_context_rebinds_tags_from_state(self) -> None:
        ensure_request_context(
            {"thread_id": "t-1", "client": "studio-api", "traffic_type": "eval_runs"}
        )
        ctx = structlog.contextvars.get_contextvars()
        assert ctx["thread_id"] == "t-1"
        assert ctx["client"] == "studio-api"
        assert ctx["traffic_type"] == "eval_runs"

    def test_ensure_request_context_skips_absent_tags(self) -> None:
        ensure_request_context({"thread_id": "t-1", "client": None, "traffic_type": ""})
        ctx = structlog.contextvars.get_contextvars()
        assert "client" not in ctx
        assert "traffic_type" not in ctx

    def test_clear_context_removes_tags(self) -> None:
        set_request_context(client="studio-web", traffic_type="eval_runs")
        clear_context()
        ctx = structlog.contextvars.get_contextvars()
        assert "client" not in ctx
        assert "traffic_type" not in ctx


class TestClientContextRegistry:
    """Verify the normalize helpers and exported constants."""

    def test_constants(self) -> None:
        assert CLIENT_HEADER == "X-Okta-One-Client"
        assert TRAFFIC_HEADER == "X-Okta-One-Traffic"
        assert DEFAULT_CLIENT == "unknown"
        assert DEFAULT_TRAFFIC == "organic"
        assert DEFAULT_CLIENT in CLIENTS
        assert DEFAULT_TRAFFIC in TRAFFIC_TYPES

    @pytest.mark.parametrize("value", sorted(CLIENTS))
    def test_normalize_client_accepts_registered(self, value: str) -> None:
        assert normalize_client(value) == value

    def test_slack_is_registered_client(self) -> None:
        assert CLIENT_SLACK == "slack"
        assert CLIENT_SLACK in CLIENTS
        assert normalize_client("slack") == "slack"

    @pytest.mark.parametrize("value", [None, "", "bogus", "STUDIO-WEB", 5, b"studio-web", ["studio-web"]])
    def test_normalize_client_defaults_on_invalid(self, value) -> None:
        assert normalize_client(value) == DEFAULT_CLIENT

    @pytest.mark.parametrize("value", sorted(TRAFFIC_TYPES))
    def test_normalize_traffic_accepts_registered(self, value: str) -> None:
        assert normalize_traffic(value) == value

    @pytest.mark.parametrize("value", [None, "", "bogus", "EVAL_RUNS", "eval", 5, b"eval_runs", ["eval_runs"]])
    def test_normalize_traffic_defaults_on_invalid(self, value) -> None:
        assert normalize_traffic(value) == DEFAULT_TRAFFIC


class TestClientTrafficLogging:
    """Every log line carries valid ``client`` and ``traffic_type`` fields."""

    def setup_method(self) -> None:
        structlog.reset_defaults()
        logging.getLogger().handlers = []
        clear_context()
        configure_logging(
            service_name="test-svc",
            environment="test",
            product="test-product",
            log_json=True,
            log_level="DEBUG",
        )
        self.stream = StringIO()
        handler = logging.StreamHandler(self.stream)
        handler.setFormatter(logging.getLogger().handlers[0].formatter)
        logging.getLogger().addHandler(handler)

    def teardown_method(self) -> None:
        clear_context()

    def _log(self, **kwargs) -> dict:
        structlog.get_logger("test.tags").info("event", **kwargs)
        return json.loads(self.stream.getvalue().strip().splitlines()[-1])

    def test_bare_line_has_defaults(self) -> None:
        record = self._log()
        assert record["client"] == "unknown"
        assert record["traffic_type"] == "organic"

    def test_bound_valid_values_appear(self) -> None:
        set_request_context(client="studio-web", traffic_type="organic_testers")
        record = self._log()
        assert record["client"] == "studio-web"
        assert record["traffic_type"] == "organic_testers"

    def test_bound_via_bind_context_appear(self) -> None:
        bind_context(client="okta-one-cli", traffic_type="eval_runs")
        record = self._log()
        assert record["client"] == "okta-one-cli"
        assert record["traffic_type"] == "eval_runs"

    def test_invalid_bound_values_collapse_to_defaults(self) -> None:
        bind_context(client="not-a-client", traffic_type="not-a-traffic")
        record = self._log()
        assert record["client"] == "unknown"
        assert record["traffic_type"] == "organic"
        assert "not-a-client" not in self.stream.getvalue()
        assert "not-a-traffic" not in self.stream.getvalue()

    def test_invalid_inline_values_collapse_to_defaults(self) -> None:
        record = self._log(client="bogus", traffic_type="bogus")
        assert record["client"] == "unknown"
        assert record["traffic_type"] == "organic"

    def test_ensure_request_context_rebinds_tags_in_logs(self) -> None:
        ensure_request_context({"client": "studio-api", "traffic_type": "eval_runs"})
        record = self._log()
        assert record["client"] == "studio-api"
        assert record["traffic_type"] == "eval_runs"

    def test_clear_context_resets_to_defaults(self) -> None:
        set_request_context(client="studio-web", traffic_type="eval_runs")
        clear_context()
        record = self._log()
        assert record["client"] == "unknown"
        assert record["traffic_type"] == "organic"

    def test_tags_are_not_redacted(self) -> None:
        set_request_context(client="okta-one-web", traffic_type="eval_runs")
        record = self._log()
        assert record["client"] == "okta-one-web"
        assert record["traffic_type"] == "eval_runs"
        assert not logging_config._is_sensitive_key("client")
        assert not logging_config._is_sensitive_key("traffic_type")

    def test_foreign_stdlib_line_has_defaults(self) -> None:
        logging.getLogger("test.tags.foreign").info("plain stdlib line")
        record = json.loads(self.stream.getvalue().strip().splitlines()[-1])
        assert record["client"] == "unknown"
        assert record["traffic_type"] == "organic"

    def test_foreign_stdlib_line_carries_bound_tags(self) -> None:
        set_request_context(client="studio-web", traffic_type="organic_testers")
        logging.getLogger("test.tags.foreign").info("plain stdlib line")
        record = json.loads(self.stream.getvalue().strip().splitlines()[-1])
        assert record["client"] == "studio-web"
        assert record["traffic_type"] == "organic_testers"

    def test_emf_metric_line_carries_tags(self) -> None:
        set_request_context(client="studio-api", traffic_type="eval_runs")
        emit_metric("TestLatency", 1, dimensions={"env": "test"})
        record = json.loads(self.stream.getvalue().strip().splitlines()[-1])
        assert record["client"] == "studio-api"
        assert record["traffic_type"] == "eval_runs"
        dims = record["_aws"]["CloudWatchMetrics"][0]["Dimensions"][0]
        assert "client" not in dims
        assert "traffic_type" not in dims


class TestMetrics:
    """Verify EMF metric emission."""

    def setup_method(self) -> None:
        structlog.reset_defaults()
        configure_logging(
            service_name="test-svc",
            environment="test",
            product="test-product",
            log_json=True,
            log_level="DEBUG",
        )

    def test_emit_metric_produces_emf_json(self) -> None:
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(logging.getLogger().handlers[0].formatter)
        logging.getLogger("observability.metrics").addHandler(handler)

        emit_metric("TestLatency", 42.5, unit="Milliseconds", dimensions={"env": "test"})

        output = stream.getvalue()
        record = json.loads(output.strip())
        assert "_aws" in record
        assert record["_aws"]["CloudWatchMetrics"][0]["Metrics"][0]["Name"] == "TestLatency"
        assert record["TestLatency"] == 42.5

    def test_emit_counter_emits_count_1(self) -> None:
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(logging.getLogger().handlers[0].formatter)
        logging.getLogger("observability.metrics").addHandler(handler)

        emit_counter("TestCount", dimensions={"op": "test"})

        output = stream.getvalue()
        record = json.loads(output.strip())
        assert record["TestCount"] == 1
        assert record["_aws"]["CloudWatchMetrics"][0]["Metrics"][0]["Unit"] == "Count"

    def test_emit_counter_with_namespace(self) -> None:
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(logging.getLogger().handlers[0].formatter)
        logging.getLogger("observability.metrics").addHandler(handler)

        emit_counter("TestCount", namespace="Custom/NS")

        output = stream.getvalue()
        record = json.loads(output.strip())
        assert record["_aws"]["CloudWatchMetrics"][0]["Namespace"] == "Custom/NS"

    def test_emit_metric_attaches_thread_id_from_context(self) -> None:
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(logging.getLogger().handlers[0].formatter)
        metrics_logger = logging.getLogger("observability.metrics")
        metrics_logger.addHandler(handler)

        bind_context(thread_id="t-123")
        try:
            emit_metric("TestLatency", 1, dimensions={"env": "test"})
        finally:
            clear_context()
            metrics_logger.removeHandler(handler)
            handler.close()

        output = stream.getvalue()
        record = json.loads(output.strip())
        assert record["thread_id"] == "t-123"
        # thread_id must not become a CloudWatch dimension (too high-cardinality)
        assert "thread_id" not in record["_aws"]["CloudWatchMetrics"][0]["Dimensions"][0]

    def test_emit_metric_without_bound_thread_id_omits_field(self) -> None:
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(logging.getLogger().handlers[0].formatter)
        metrics_logger = logging.getLogger("observability.metrics")
        metrics_logger.addHandler(handler)

        try:
            emit_metric("TestLatency", 1, dimensions={"env": "test"})
        finally:
            metrics_logger.removeHandler(handler)
            handler.close()

        output = stream.getvalue()
        record = json.loads(output.strip())
        assert "thread_id" not in record

    def test_emit_metric_explicit_extra_field_wins_over_context(self) -> None:
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(logging.getLogger().handlers[0].formatter)
        metrics_logger = logging.getLogger("observability.metrics")
        metrics_logger.addHandler(handler)

        bind_context(thread_id="from-context")
        try:
            emit_metric(
                "TestLatency", 1, extra_fields={"thread_id": "explicit"}
            )
        finally:
            clear_context()
            metrics_logger.removeHandler(handler)
            handler.close()

        output = stream.getvalue()
        record = json.loads(output.strip())
        assert record["thread_id"] == "explicit"

    def test_emit_metric_demotes_explicit_thread_id_dimension(self) -> None:
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(logging.getLogger().handlers[0].formatter)
        metrics_logger = logging.getLogger("observability.metrics")
        metrics_logger.addHandler(handler)

        try:
            emit_metric(
                "TestLatency", 1, dimensions={"env": "test", "thread_id": "t-456"}
            )
        finally:
            metrics_logger.removeHandler(handler)
            handler.close()

        output = stream.getvalue()
        record = json.loads(output.strip())
        # thread_id must never appear as a CloudWatch dimension, even if the
        # caller explicitly passed it via `dimensions=` — it should be
        # demoted to a plain field instead.
        dims_declared = record["_aws"]["CloudWatchMetrics"][0]["Dimensions"][0]
        assert "thread_id" not in dims_declared
        assert "env" in dims_declared
        assert record["thread_id"] == "t-456"


class TestDiagnosticBuffer:
    """Verify the debug buffer flushes on error."""

    def setup_method(self) -> None:
        structlog.reset_defaults()
        logging.getLogger().handlers = []
        configure_logging(
            service_name="test-svc",
            environment="test",
            product="test-product",
            log_json=True,
            log_level="DEBUG",
            buffer_capacity=5,
        )

    def test_flush_debug_buffer_does_not_raise(self) -> None:
        logger = logging.getLogger("test.buffer")
        logger.debug("buffered message 1")
        logger.debug("buffered message 2")

        # Should not raise — flushes buffered DEBUG records to stdout
        flush_debug_buffer()

    def test_flush_debug_buffer_redacts_structlog_native_secret(self) -> None:
        # DiagnosticBufferHandler.emit_buffer() writes via flush_target, a
        # second StreamHandler not reachable through root.handlers — reach
        # into it directly to capture what actually gets flushed.
        buf = get_diagnostic_buffer()
        assert buf is not None, "configure_logging() should have attached a diagnostic buffer"
        stream = StringIO()
        buf._target.stream = stream

        logger = structlog.get_logger("test.buffer.structlog")
        logger.debug("leak", password="hunter2")
        flush_debug_buffer()

        output = stream.getvalue()
        assert "hunter2" not in output
        record = json.loads(output.strip())
        assert record["password"] == "[REDACTED]"

    def test_flush_debug_buffer_redacts_foreign_stdlib_secret(self) -> None:
        buf = get_diagnostic_buffer()
        assert buf is not None, "configure_logging() should have attached a diagnostic buffer"
        stream = StringIO()
        buf._target.stream = stream

        # A raw stdlib logger has no structlog event_dict — only the
        # rendered message text flows through foreign_pre_chain, so embed
        # a value-shaped secret in the message itself.
        logger = logging.getLogger("test.buffer.foreign")
        logger.debug("token leak: %s", "AKIAIOSFODNN7EXAMPLE")
        flush_debug_buffer()

        output = stream.getvalue()
        assert "AKIAIOSFODNN7EXAMPLE" not in output


class TestSecretRedaction:
    """Verify credential-bearing keys/values are masked before rendering."""

    def setup_method(self) -> None:
        structlog.reset_defaults()
        logging.getLogger().handlers = []
        configure_logging(
            service_name="test-svc",
            environment="test",
            product="test-product",
            log_json=True,
            log_level="DEBUG",
        )
        self.stream = StringIO()
        handler = logging.StreamHandler(self.stream)
        handler.setFormatter(logging.getLogger().handlers[0].formatter)
        logging.getLogger().addHandler(handler)

    def _log(self, **kwargs) -> dict:
        logger = structlog.get_logger("test.redact")
        logger.info("event", **kwargs)
        return json.loads(self.stream.getvalue().strip())

    def test_redacts_top_level_sensitive_key(self) -> None:
        record = self._log(password="hunter2")
        assert record["password"] == "[REDACTED]"

    def test_redacts_hyphenated_case_insensitive_key(self) -> None:
        record = self._log(**{"API-Key": "abc123"})
        assert record["API-Key"] == "[REDACTED]"

    def test_does_not_redact_token_count_lookalike_keys(self) -> None:
        record = self._log(
            user_id="u-1",
            session_id="s-1",
            max_tokens=4096,
            total_tokens=123,
            input_tokens=10,
            output_tokens=5,
            token_count=15,
        )
        assert record["user_id"] == "u-1"
        assert record["session_id"] == "s-1"
        assert record["max_tokens"] == 4096
        assert record["total_tokens"] == 123
        assert record["input_tokens"] == 10
        assert record["output_tokens"] == 5
        assert record["token_count"] == 15

    def test_redacts_nested_dict_value(self) -> None:
        record = self._log(
            headers={"Authorization": "Bearer abc.def.ghi", "Content-Type": "application/json"}
        )
        assert record["headers"]["Authorization"] == "[REDACTED]"
        assert record["headers"]["Content-Type"] == "application/json"

    def test_redacts_secret_inside_list_of_dicts(self) -> None:
        record = self._log(items=[{"token": "abc"}, {"name": "ok"}])
        assert record["items"][0]["token"] == "[REDACTED]"
        assert record["items"][1]["name"] == "ok"

    def test_preserves_tuple_type_when_redacting_nested_value(self) -> None:
        # JSON has no tuple type, so this is a direct unit test of
        # _redact_value rather than the JSON-capture helper — a tuple must
        # stay a tuple (not silently become a list), since console-mode
        # rendering shows the difference.
        result = logging_config._redact_value("coords", (1, 2, 3))
        assert isinstance(result, tuple)
        assert result == (1, 2, 3)

        result = logging_config._redact_value("items", ({"token": "abc"}, {"name": "ok"}))
        assert isinstance(result, tuple)
        assert result[0]["token"] == "[REDACTED]"
        assert result[1]["name"] == "ok"

    def test_redacts_bearer_token_in_message_string(self) -> None:
        record = self._log(detail="calling api Authorization: Bearer abc.def.ghi123")
        assert "abc.def.ghi123" not in record["detail"]
        assert "calling api" in record["detail"]

    def test_redacts_jwt_shaped_value(self) -> None:
        jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"
        record = self._log(detail=f"got {jwt}")
        assert jwt not in record["detail"]

    def test_redacts_aws_access_key_id_shape(self) -> None:
        record = self._log(detail="key AKIAIOSFODNN7EXAMPLE in use")
        assert "AKIAIOSFODNN7EXAMPLE" not in record["detail"]

    def test_redacts_url_embedded_credentials(self) -> None:
        record = self._log(detail="postgres://user:s3cr3t@host:5432/db")
        assert "s3cr3t" not in record["detail"]

    def test_redaction_depth_bound_raises_and_does_not_emit(self) -> None:
        # A container past _MAX_REDACT_DEPTH can't be safely scanned for
        # secrets, so the log call raises rather than silently emitting
        # (possibly-unredacted) content or a lossy truncation marker. The
        # call site finds out immediately instead of a secret slipping
        # through unnoticed.
        nested: dict = {"password": "buried"}
        for _ in range(10):
            nested = {"child": nested}

        logger = structlog.get_logger("test.redact")
        with pytest.raises(logging_config.LogDepthExceededError):
            logger.info("event", deep=nested)

        assert self.stream.getvalue() == ""

    def test_redacts_known_env_secret_value_under_any_field_name(self, monkeypatch) -> None:
        # A secret's actual VALUE is masked wherever it shows up in a log
        # line, even under a field name no static deny-list would catch —
        # this is what keeps the redaction from going stale as new call
        # sites log the same underlying secret under a new name.
        monkeypatch.setenv("THIRD_PARTY_WEBHOOK_SECRET", "sup3rsecretvalue123")
        refresh_env_secrets()
        record = self._log(unrelated_field="calling vendor with sup3rsecretvalue123 in payload")
        assert "sup3rsecretvalue123" not in record["unrelated_field"]

    def test_ignores_env_values_below_length_threshold(self) -> None:
        # Short values (flags, single-digit ports, etc.) are excluded even
        # if the env var's name looks sensitive, to avoid mass-redacting
        # short common substrings elsewhere in logs.
        assert not any(len(v) < 6 for v in logging_config._env_secret_values)

    def test_does_not_treat_non_sensitive_env_vars_as_secrets(self, monkeypatch) -> None:
        monkeypatch.setenv("SOME_FEATURE_FLAG", "enabled-for-everyone")
        refresh_env_secrets()
        record = self._log(detail="flag state: enabled-for-everyone")
        assert record["detail"] == "flag state: enabled-for-everyone"

    def test_redacts_env_var_named_with_bare_token_suffix(self, monkeypatch) -> None:
        # _is_sensitive_key() (used for direct field redaction) deliberately
        # excludes a bare "token" substring to protect max_tokens/
        # total_tokens fields — env var *names* use a broader matcher
        # (_is_sensitive_env_key) that does include it, so GITHUB_TOKEN /
        # TEST_AUTH_TOKEN style names still get their values captured.
        monkeypatch.setenv("GITHUB_TOKEN", "ghp_abcdef123456")
        refresh_env_secrets()
        record = self._log(unrelated_field="cloning with ghp_abcdef123456 set")
        assert "ghp_abcdef123456" not in record["unrelated_field"]
