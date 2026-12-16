"""
Main Testing Agent for React Agent Validation

This agent orchestrates different types of testing and provides a unified interface
for validating the React Agent across multiple dimensions.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class TestDimension(Enum):
    """Enumeration of available test dimensions."""
    LOAD_PERFORMANCE = "load_performance"
    SOURCE_VALIDATION = "source_validation"
    DATA_MASKING = "data_masking"
    ACCESS_CONTROL = "access_control"
    MCP_CONNECTIVITY = "mcp_connectivity"
    ACCURACY = "accuracy"
    ALL = "all"


class TestingAgent:
    """
    Main testing agent that coordinates different testing modules.

    This agent can run tests across 6 dimensions:
    1. Load & Performance - Concurrent load, latency, throughput
    2. Source Validation - Citation URL accessibility and accuracy
    3. Data Masking - PII redaction verification
    4. Access Control - Cross-agent/POD data leakage prevention
    5. MCP Connectivity - MCP server health and failover
    6. Accuracy - Response quality and correctness
    """

    def __init__(
        self,
        agent_graph,
        agent_id: str = None,
        config: Optional[Dict[str, Any]] = None
    ):
        """
        Initialize the Testing Agent.

        Args:
            agent_graph: The compiled React agent graph to test
            agent_id: Agent ID to use for testing (required)
            config: Optional configuration dictionary
        """
        self.agent_graph = agent_graph
        if not agent_id:
            raise ValueError("agent_id is required. Pass agent_id explicitly or use agent fixtures from bot_tests.")
        self.agent_id = agent_id
        self.config = config or {}

        self._load_tester = None
        self._source_validator = None
        self._masking_validator = None
        self._access_validator = None
        self._mcp_validator = None
        self._accuracy_validator = None

        self.test_results: Dict[str, Any] = {}
        self.test_start_time: Optional[datetime] = None
        self.test_end_time: Optional[datetime] = None

        logger.info(f"Testing Agent initialized for agent_id: {agent_id}")

    @property
    def load_tester(self):
        """Lazy load the load performance tester."""
        if self._load_tester is None:
            from tdi_ai_testing.performance.load_performance import LoadPerformanceTester
            self._load_tester = LoadPerformanceTester(
                self.agent_graph,
                self.agent_id,
                self.config
            )
        return self._load_tester

    @property
    def source_validator(self):
        """Lazy load the source validator."""
        if self._source_validator is None:
            logger.warning("Source validation not yet implemented")
            return None
        return self._source_validator

    @property
    def masking_validator(self):
        """Lazy load the data masking validator."""
        if self._masking_validator is None:
            logger.warning("Data masking validation not yet implemented")
            return None
        return self._masking_validator

    @property
    def access_validator(self):
        """Lazy load the access control validator."""
        if self._access_validator is None:
            logger.warning("Access control validation not yet implemented")
            return None
        return self._access_validator

    @property
    def mcp_validator(self):
        """Lazy load the MCP connectivity validator."""
        if self._mcp_validator is None:
            logger.warning("MCP connectivity validation not yet implemented")
            return None
        return self._mcp_validator

    @property
    def accuracy_validator(self):
        """Lazy load the accuracy validator."""
        if self._accuracy_validator is None:
            logger.warning("Accuracy validation not yet implemented")
            return None
        return self._accuracy_validator

    async def run_tests(
        self,
        dimensions: List[TestDimension],
        **test_params
    ) -> Dict[str, Any]:
        """
        Run tests for specified dimensions.

        Args:
            dimensions: List of test dimensions to run
            **test_params: Additional parameters for specific tests

        Returns:
            Dictionary containing all test results
        """
        self.test_start_time = datetime.now()
        logger.info(f"Starting tests for dimensions: {[d.value for d in dimensions]}")

        results = {
            "test_session": {
                "start_time": self.test_start_time.isoformat(),
                "agent_id": self.agent_id,
                "dimensions_tested": [d.value for d in dimensions]
            },
            "results": {}
        }

        for dimension in dimensions:
            logger.info(f"Running {dimension.value} tests...")

            try:
                if dimension == TestDimension.LOAD_PERFORMANCE:
                    result = await self._run_load_performance_tests(**test_params)
                    results["results"]["load_performance"] = result

                elif dimension == TestDimension.SOURCE_VALIDATION:
                    result = await self._run_source_validation_tests(**test_params)
                    results["results"]["source_validation"] = result

                elif dimension == TestDimension.DATA_MASKING:
                    result = await self._run_data_masking_tests(**test_params)
                    results["results"]["data_masking"] = result

                elif dimension == TestDimension.ACCESS_CONTROL:
                    result = await self._run_access_control_tests(**test_params)
                    results["results"]["access_control"] = result

                elif dimension == TestDimension.MCP_CONNECTIVITY:
                    result = await self._run_mcp_connectivity_tests(**test_params)
                    results["results"]["mcp_connectivity"] = result

                elif dimension == TestDimension.ACCURACY:
                    result = await self._run_accuracy_tests(**test_params)
                    results["results"]["accuracy"] = result

            except Exception as error:
                logger.error(f"Error running {dimension.value} tests: {error}")
                results["results"][dimension.value] = {
                    "status": "error",
                    "error": str(error)
                }

        self.test_end_time = datetime.now()
        results["test_session"]["end_time"] = self.test_end_time.isoformat()
        results["test_session"]["duration_seconds"] = (
            self.test_end_time - self.test_start_time
        ).total_seconds()

        self.test_results = results
        return results

    async def _run_load_performance_tests(self, **params) -> Dict[str, Any]:
        num_queries = params.get("num_queries", 10)
        workers = params.get("workers", 5)
        mode = params.get("mode", "concurrent")

        test_params = {
            "num_queries": num_queries,
            "workers": workers,
            "mode": mode
        }

        if mode == "sustained":
            if "sustained_duration" in params:
                test_params["sustained_duration"] = params["sustained_duration"]
            if "sustained_rate" in params:
                test_params["sustained_rate"] = params["sustained_rate"]
            if "monitoring_interval" in params:
                test_params["monitoring_interval"] = params["monitoring_interval"]

        return await self.load_tester.run_test(**test_params)

    async def _run_source_validation_tests(self, **params) -> Dict[str, Any]:
        return {
            "status": "not_implemented",
            "message": "Source validation tests not yet implemented"
        }

    async def _run_data_masking_tests(self, **params) -> Dict[str, Any]:
        return {
            "status": "not_implemented",
            "message": "Data masking tests not yet implemented"
        }

    async def _run_access_control_tests(self, **params) -> Dict[str, Any]:
        return {
            "status": "not_implemented",
            "message": "Access control tests not yet implemented"
        }

    async def _run_mcp_connectivity_tests(self, **params) -> Dict[str, Any]:
        return {
            "status": "not_implemented",
            "message": "MCP connectivity tests not yet implemented"
        }

    async def _run_accuracy_tests(self, **params) -> Dict[str, Any]:
        return {
            "status": "not_implemented",
            "message": "Accuracy tests not yet implemented"
        }

    def get_summary(self) -> Dict[str, Any]:
        if not self.test_results:
            return {"status": "no_tests_run"}

        summary = {
            "test_session": self.test_results.get("test_session", {}),
            "dimensions_tested": len(self.test_results.get("results", {})),
            "summary_by_dimension": {}
        }

        for dimension, result in self.test_results.get("results", {}).items():
            if isinstance(result, dict):
                summary["summary_by_dimension"][dimension] = {
                    "status": result.get("status", "unknown"),
                    "key_metrics": self._extract_key_metrics(dimension, result)
                }

        return summary

    def _extract_key_metrics(self, dimension: str, result: Dict[str, Any]) -> Dict[str, Any]:
        if dimension == "load_performance":
            return {
                "total_requests": result.get("total_requests", 0),
                "success_rate": result.get("success_rate", 0),
                "avg_latency": result.get("metrics", {}).get("mean_latency", 0),
                "throughput": result.get("metrics", {}).get("throughput", 0)
            }
        return {}

    def save_results(self, filepath: str):
        import json

        with open(filepath, "w") as file:
            json.dump(self.test_results, file, indent=2, default=str)

        logger.info(f"Test results saved to {filepath}")
