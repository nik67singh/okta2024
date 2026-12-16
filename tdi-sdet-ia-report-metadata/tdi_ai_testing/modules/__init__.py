"""Testing modules for different testing dimensions.

Uses lazy exports to avoid circular imports during package initialization.
"""

from __future__ import annotations

from importlib import import_module

__all__ = [
	"LoadPerformanceTester",
	"TestingAgent",
	"TestDimension",
	"TestRunner",
	"quick_load_test",
	"LangSmithTestingAgent",
	"create_langsmith_testing_agent",
]


def __getattr__(name: str):
	if name in {"LangSmithTestingAgent", "create_langsmith_testing_agent"}:
		mod = import_module("tdi_ai_testing.modules.langsmith_agent")
		return getattr(mod, name)
	if name in {"TestRunner", "quick_load_test"}:
		mod = import_module("tdi_ai_testing.modules.test_runner")
		return getattr(mod, name)
	if name in {"TestingAgent", "TestDimension"}:
		mod = import_module("tdi_ai_testing.modules.testing_agent")
		return getattr(mod, name)
	if name == "LoadPerformanceTester":
		mod = import_module("tdi_ai_testing.performance.load_performance")
		return getattr(mod, name)
	raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
