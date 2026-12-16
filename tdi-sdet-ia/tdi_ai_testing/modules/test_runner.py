"""
Test Runner

Main interface for running tests programmatically.
"""

import logging
from typing import Dict, Any, Optional


from tdi_ai_testing.modules.testing_agent import TestingAgent, TestDimension
from tdi_ai_testing.utils.report_generator import ReportGenerator
from tdi_ai_testing.utils.report_publisher import build_load_metrics_payload, publish_report_with_json

logger = logging.getLogger(__name__)


class TestRunner:
    """
    High-level interface for running tests.

    Provides simplified methods for common testing scenarios.
    """

    def __init__(self, agent_graph, agent_id: str = None, config: Optional[Dict[str, Any]] = None):
        """
        Initialize Test Runner.

        Args:
            agent_graph: Compiled React agent graph
            agent_id: Agent ID for testing (required)
            config: Optional configuration
        """
        if not agent_id:
            raise ValueError("agent_id is required. Pass agent_id explicitly or use agent fixtures from bot_tests.")
        self.agent = TestingAgent(agent_graph, agent_id, config)
        self.results: Optional[Dict[str, Any]] = None

    async def run_load_test(
        self,
        num_queries: int = 10,
        workers: int = 5,
        mode: str = "concurrent",
        sustained_duration: Optional[int] = None,
        sustained_rate: Optional[float] = None,
        monitoring_interval: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Run a load/performance test.
        """
        logger.info(f"Running load test: mode={mode}, workers={workers}")

        test_params = {
            "dimensions": [TestDimension.LOAD_PERFORMANCE],
            "num_queries": num_queries,
            "workers": workers,
            "mode": mode,
        }

        if mode == "sustained":
            if sustained_duration is not None:
                test_params["sustained_duration"] = sustained_duration
            if sustained_rate is not None:
                test_params["sustained_rate"] = sustained_rate
            if monitoring_interval is not None:
                test_params["monitoring_interval"] = monitoring_interval

        results = await self.agent.run_tests(**test_params)
        self.results = results
        return results

    async def run_all_tests(self, **params) -> Dict[str, Any]:
        """Run all available test dimensions."""
        logger.info("Running all test dimensions")

        dimensions = [
            TestDimension.LOAD_PERFORMANCE,
            TestDimension.SOURCE_VALIDATION,
            TestDimension.DATA_MASKING,
            TestDimension.ACCESS_CONTROL,
            TestDimension.MCP_CONNECTIVITY,
            TestDimension.ACCURACY,
        ]

        results = await self.agent.run_tests(dimensions=dimensions, **params)
        self.results = results
        return results

    def get_summary(self) -> str:
        """Get formatted summary of last test run."""
        if not self.results:
            return "No tests have been run yet."
        return ReportGenerator.generate_text_summary(self.results)

    def save_report(self, filepath: str, format: str = "json"):
        """Save test report to file."""
        if not self.results:
            raise ValueError("No test results to save. Run tests first.")

        if format == "json":
            ReportGenerator.generate_json_report(self.results, filepath)
        elif format == "markdown":
            content = ReportGenerator.generate_markdown_report(self.results)
            with open(filepath, "w") as file:
                file.write(content)
        elif format == "text":
            content = ReportGenerator.generate_text_summary(self.results)
            with open(filepath, "w") as file:
                file.write(content)
        elif format == "html":
            ReportGenerator.generate_html_report(self.results, filepath)

            # Also emit JSON metrics sidecar and upload both artifacts to S3.
            try:
                payload = build_load_metrics_payload(self.results, source="test-runner")
                publish_report_with_json(
                    report_path=filepath,
                    payload=payload,
                    category="load-tests",
                )
            except Exception as e:
                logger.warning("Report publish step failed for '%s': %s", filepath, e)
        else:
            raise ValueError(f"Invalid format: {format}. Use 'json', 'markdown', 'text', or 'html'")

        logger.info(f"Report saved to {filepath}")

    def print_summary(self):
        """Print test summary to console."""
        print(self.get_summary())


async def quick_load_test(agent_graph, num_queries: int = 10, workers: int = 5, agent_id: str = None):
    """Quick load test with default settings."""
    runner = TestRunner(agent_graph, agent_id=agent_id)
    results = await runner.run_load_test(num_queries=num_queries, workers=workers)
    runner.print_summary()
    return results
