"""
Performance Baseline Management.

Stores and compares performance metrics against baselines to detect regressions.

Usage
-----
    from tdi_ai_testing.performance.core.baseline_manager import (
        BaselineManager,
        PerformanceBaseline,
    )

    # Create baseline
    baseline = PerformanceBaseline(
        test_name="concurrent_100_users",
        success_rate=98.5,
        p95_latency=5.2,
        p99_latency=7.8,
        throughput=15.3,
    )

    # Save baseline
    manager = BaselineManager()
    manager.save_baseline(baseline)

    # Compare against baseline
    regression = manager.check_regression(
        test_name="concurrent_100_users",
        current_metrics={"success_rate": 89.2, "p95_latency": 6.8},
    )

    if regression.has_regression:
        print(f"Regression detected: {regression.summary}")
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class PerformanceBaseline:
    """
    Performance baseline metrics for a test.

    Attributes
    ----------
    test_name : str
        Unique test identifier
    success_rate : float
        Baseline success rate (%)
    p95_latency : float
        Baseline P95 latency (seconds)
    p99_latency : float
        Baseline P99 latency (seconds)
    throughput : float
        Baseline throughput (req/s)
    avg_latency : float, optional
        Baseline average latency (seconds)
    max_latency : float, optional
        Baseline max latency (seconds)
    error_rate : float, optional
        Baseline error rate (%)
    timestamp : str, optional
        When baseline was established
    commit_sha : str, optional
        Git commit SHA when baseline was set
    environment : str, optional
        Environment (dev, staging, prod)
    bot_type : str, optional
        Bot type (external_cs, ask_bt)
    """
    test_name: str
    success_rate: float
    p95_latency: float
    p99_latency: float
    throughput: float
    avg_latency: float = 0.0
    max_latency: float = 0.0
    error_rate: float = 0.0
    timestamp: str = ""
    commit_sha: str = ""
    environment: str = "dev"
    bot_type: str = ""

    def __post_init__(self):
        """Set timestamp if not provided."""
        if not self.timestamp:
            self.timestamp = datetime.utcnow().isoformat()


@dataclass
class RegressionResult:
    """
    Result from regression check.

    Attributes
    ----------
    has_regression : bool
        Whether regression was detected
    summary : str
        Human-readable summary
    regressions : list[dict]
        List of specific regressions detected
    improvements : list[dict]
        List of improvements detected
    baseline : PerformanceBaseline
        The baseline used for comparison
    current_metrics : dict
        Current test metrics
    """
    has_regression: bool
    summary: str
    regressions: list[dict]
    improvements: list[dict]
    baseline: PerformanceBaseline
    current_metrics: dict


class BaselineManager:
    """
    Manages performance baselines for regression detection.

    Stores baselines in JSON file, compares current metrics against baselines.
    """

    def __init__(self, baseline_dir: str | None = None):
        """
        Initialize baseline manager.

        Parameters
        ----------
        baseline_dir : str, optional
            Directory for baseline files (defaults to tdi_ai_testing/performance/baselines/)
        """
        if baseline_dir is None:
            # Default to baselines directory in performance tests
            baseline_dir = os.path.join(
                os.path.dirname(os.path.dirname(__file__)),
                "baselines"
            )

        self.baseline_dir = Path(baseline_dir)
        self.baseline_dir.mkdir(parents=True, exist_ok=True)

        self.baseline_file = self.baseline_dir / "performance_baselines.json"
        self.baselines: dict[str, PerformanceBaseline] = {}

        # Load existing baselines
        self._load_baselines()

    def _load_baselines(self):
        """Load baselines from file."""
        if not self.baseline_file.exists():
            logger.info(f"No baseline file found at {self.baseline_file}")
            return

        try:
            with open(self.baseline_file, 'r') as f:
                data = json.load(f)

            for test_name, baseline_data in data.items():
                self.baselines[test_name] = PerformanceBaseline(**baseline_data)

            logger.info(f"Loaded {len(self.baselines)} baselines from {self.baseline_file}")

        except Exception as e:
            logger.error(f"Failed to load baselines: {e}")

    def save_baseline(self, baseline: PerformanceBaseline):
        """
        Save or update a baseline.

        Parameters
        ----------
        baseline : PerformanceBaseline
            Baseline to save
        """
        self.baselines[baseline.test_name] = baseline
        self._write_baselines()

        logger.info(f"Saved baseline for {baseline.test_name}")

    def _write_baselines(self):
        """Write all baselines to file."""
        data = {
            test_name: asdict(baseline)
            for test_name, baseline in self.baselines.items()
        }

        with open(self.baseline_file, 'w') as f:
            json.dump(data, f, indent=2)

    def get_baseline(self, test_name: str) -> PerformanceBaseline | None:
        """
        Get baseline for a test.

        Parameters
        ----------
        test_name : str
            Test identifier

        Returns
        -------
        PerformanceBaseline | None
            Baseline or None if not found
        """
        return self.baselines.get(test_name)

    def check_regression(
        self,
        test_name: str,
        current_metrics: dict[str, float],
        thresholds: dict[str, float] | None = None,
    ) -> RegressionResult:
        """
        Check for performance regression.

        Parameters
        ----------
        test_name : str
            Test identifier
        current_metrics : dict
            Current test metrics
        thresholds : dict, optional
            Custom regression thresholds (defaults to standard thresholds)

        Returns
        -------
        RegressionResult
            Regression check result
        """
        baseline = self.get_baseline(test_name)

        if baseline is None:
            return RegressionResult(
                has_regression=False,
                summary=f"No baseline found for {test_name}",
                regressions=[],
                improvements=[],
                baseline=PerformanceBaseline(
                    test_name=test_name,
                    success_rate=0,
                    p95_latency=0,
                    p99_latency=0,
                    throughput=0,
                ),
                current_metrics=current_metrics,
            )

        # Default thresholds
        if thresholds is None:
            thresholds = {
                "success_rate": 5.0,  # 5% decrease is regression
                "p95_latency": 20.0,  # 20% increase is regression
                "p99_latency": 20.0,  # 20% increase is regression
                "throughput": 15.0,   # 15% decrease is regression
                "avg_latency": 20.0,  # 20% increase is regression
                "error_rate": 5.0,    # 5% increase is regression
            }

        regressions = []
        improvements = []

        # Check success_rate (higher is better)
        if "success_rate" in current_metrics:
            current = current_metrics["success_rate"]
            baseline_val = baseline.success_rate
            pct_change = ((current - baseline_val) / baseline_val * 100) if baseline_val > 0 else 0

            if pct_change < -thresholds["success_rate"]:
                regressions.append({
                    "metric": "success_rate",
                    "baseline": baseline_val,
                    "current": current,
                    "change_pct": pct_change,
                    "threshold": -thresholds["success_rate"],
                })
            elif pct_change > thresholds["success_rate"]:
                improvements.append({
                    "metric": "success_rate",
                    "baseline": baseline_val,
                    "current": current,
                    "change_pct": pct_change,
                })

        # Check p95_latency (lower is better)
        if "p95_latency" in current_metrics:
            current = current_metrics["p95_latency"]
            baseline_val = baseline.p95_latency
            pct_change = ((current - baseline_val) / baseline_val * 100) if baseline_val > 0 else 0

            if pct_change > thresholds["p95_latency"]:
                regressions.append({
                    "metric": "p95_latency",
                    "baseline": baseline_val,
                    "current": current,
                    "change_pct": pct_change,
                    "threshold": thresholds["p95_latency"],
                })
            elif pct_change < -thresholds["p95_latency"]:
                improvements.append({
                    "metric": "p95_latency",
                    "baseline": baseline_val,
                    "current": current,
                    "change_pct": pct_change,
                })

        # Check p99_latency (lower is better)
        if "p99_latency" in current_metrics:
            current = current_metrics["p99_latency"]
            baseline_val = baseline.p99_latency
            pct_change = ((current - baseline_val) / baseline_val * 100) if baseline_val > 0 else 0

            if pct_change > thresholds["p99_latency"]:
                regressions.append({
                    "metric": "p99_latency",
                    "baseline": baseline_val,
                    "current": current,
                    "change_pct": pct_change,
                    "threshold": thresholds["p99_latency"],
                })
            elif pct_change < -thresholds["p99_latency"]:
                improvements.append({
                    "metric": "p99_latency",
                    "baseline": baseline_val,
                    "current": current,
                    "change_pct": pct_change,
                })

        # Check throughput (higher is better)
        if "throughput" in current_metrics:
            current = current_metrics["throughput"]
            baseline_val = baseline.throughput
            pct_change = ((current - baseline_val) / baseline_val * 100) if baseline_val > 0 else 0

            if pct_change < -thresholds["throughput"]:
                regressions.append({
                    "metric": "throughput",
                    "baseline": baseline_val,
                    "current": current,
                    "change_pct": pct_change,
                    "threshold": -thresholds["throughput"],
                })
            elif pct_change > thresholds["throughput"]:
                improvements.append({
                    "metric": "throughput",
                    "baseline": baseline_val,
                    "current": current,
                    "change_pct": pct_change,
                })

        # Build summary
        has_regression = len(regressions) > 0

        if has_regression:
            summary_parts = [f"{len(regressions)} regression(s) detected:"]
            for reg in regressions:
                summary_parts.append(
                    f"  • {reg['metric']}: {reg['baseline']:.2f} → {reg['current']:.2f} "
                    f"({reg['change_pct']:+.1f}%)"
                )
            summary = "\n".join(summary_parts)
        else:
            summary = "No regressions detected"

            if improvements:
                summary += f"\n{len(improvements)} improvement(s) detected!"

        return RegressionResult(
            has_regression=has_regression,
            summary=summary,
            regressions=regressions,
            improvements=improvements,
            baseline=baseline,
            current_metrics=current_metrics,
        )

    def print_regression_result(self, result: RegressionResult):
        """Print formatted regression check result."""
        logger.info("")
        logger.info("=" * 80)
        logger.info("🔍 PERFORMANCE REGRESSION CHECK")
        logger.info("=" * 80)

        if result.has_regression:
            logger.warning("❌ REGRESSIONS DETECTED")
            logger.warning("")

            for reg in result.regressions:
                logger.warning(
                    f"  {reg['metric']}:"
                )
                logger.warning(
                    f"    Baseline: {reg['baseline']:.2f}"
                )
                logger.warning(
                    f"    Current:  {reg['current']:.2f}"
                )
                logger.warning(
                    f"    Change:   {reg['change_pct']:+.1f}%"
                )
                logger.warning("")
        else:
            logger.info("✅ NO REGRESSIONS")
            logger.info("")

        if result.improvements:
            logger.info(f"🎉 {len(result.improvements)} IMPROVEMENTS:")
            logger.info("")

            for imp in result.improvements:
                logger.info(
                    f"  {imp['metric']}: {imp['baseline']:.2f} → "
                    f"{imp['current']:.2f} ({imp['change_pct']:+.1f}%)"
                )

        logger.info("=" * 80)

    def update_baseline_from_metrics(
        self,
        test_name: str,
        metrics: dict[str, float],
        force: bool = False,
    ) -> bool:
        """
        Update baseline from current metrics (if improved or forced).

        Parameters
        ----------
        test_name : str
            Test identifier
        metrics : dict
            Current metrics
        force : bool
            Force update even if not improved

        Returns
        -------
        bool
            Whether baseline was updated
        """
        regression = self.check_regression(test_name, metrics)

        # Update if forced or if there are improvements and no regressions
        should_update = force or (
            len(regression.improvements) > 0 and
            len(regression.regressions) == 0
        )

        if should_update:
            baseline = PerformanceBaseline(
                test_name=test_name,
                success_rate=metrics.get("success_rate", 0),
                p95_latency=metrics.get("p95_latency", 0),
                p99_latency=metrics.get("p99_latency", 0),
                throughput=metrics.get("throughput", 0),
                avg_latency=metrics.get("avg_latency", 0),
                max_latency=metrics.get("max_latency", 0),
                error_rate=metrics.get("error_rate", 0),
                environment=metrics.get("environment", "dev"),
                bot_type=metrics.get("bot_type", ""),
            )

            self.save_baseline(baseline)
            logger.info(f"✅ Updated baseline for {test_name}")
            return True
        else:
            logger.info(f"⏭️  Skipped baseline update for {test_name} (no improvements)")
            return False
