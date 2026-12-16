"""
Metric Table Generator - Captures performance results in structured table format.

Generates tables similar to the technical performance test plan format with:
- Test Run ID, Scenario, N Users, M Threads, Latencies, Throughput, Resources, Errors, Context Check
"""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class PerformanceTestRun:
    """
    Structured performance test run data matching the technical test plan format.

    Attributes similar to the performance test plan table:
    - Test Run ID, Scenario, N Users, M Thread Turns per user
    - Total Turns, Avg Turns, Latencies (First, Follow-up 95p)
    - Throughput, CPU %, Memory, Error Rate %
    - Context Check (Pass/Fail), Notes/Breaking Point
    """
    test_run_id: int
    scenario: str
    n_users_concurrent: int
    m_thread_turns_per_user: int
    total_turns: int
    avg_turns: float
    avg_first_latency_ms: float
    p95_followup_latency_ms: float
    total_throughput_turns_per_sec: float
    avg_cpu_percent: float
    avg_memory_gb: float
    error_rate_percent: float
    context_check: str  # "Pass", "Fail", or "N/A"
    notes_breaking_point: str

    # Additional metadata
    timestamp: str = ""
    duration_seconds: float = 0.0
    bot_type: str = ""
    environment: str = ""

    def __post_init__(self):
        """Set timestamp if not provided."""
        if not self.timestamp:
            self.timestamp = datetime.utcnow().isoformat()


class MetricTableGenerator:
    """
    Generates performance metric tables in structured format.

    Outputs to CSV and formatted text tables matching the test plan format.
    """

    def __init__(self, output_dir: str = "test_reports"):
        """
        Initialize metric table generator.

        Parameters
        ----------
        output_dir : str
            Directory for output files
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.test_runs: list[PerformanceTestRun] = []

    def add_test_run(self, test_run: PerformanceTestRun):
        """
        Add a test run to the table.

        Parameters
        ----------
        test_run : PerformanceTestRun
            Test run data to add
        """
        self.test_runs.append(test_run)
        logger.info(f"Added test run: {test_run.scenario} (ID: {test_run.test_run_id})")

    def generate_csv(self, filename: str | None = None) -> Path:
        """
        Generate CSV file with all test runs.

        Parameters
        ----------
        filename : str, optional
            Output filename (auto-generated if not provided)

        Returns
        -------
        Path
            Path to generated CSV file
        """
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"performance_metrics_{timestamp}.csv"

        csv_path = self.output_dir / filename

        # Define CSV columns matching the test plan table
        fieldnames = [
            "Test Run ID",
            "Scenario",
            "N Users (Concurrent)",
            "M Thread Turns (per user)",
            "Total Turns",
            "Avg Turns",
            "Avg First Latency (ms)",
            "95p Follow-up Latency (ms)",
            "Total Throughput (Turns/s)",
            "Avg CPU %",
            "Avg Memory (GB)",
            "Error Rate %",
            "Context Check (Pass/Fail)",
            "Notes/Breaking Point",
            "Timestamp",
            "Duration (s)",
            "Bot Type",
            "Environment",
        ]

        with open(csv_path, 'w', newline='') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

            for run in self.test_runs:
                writer.writerow({
                    "Test Run ID": run.test_run_id,
                    "Scenario": run.scenario,
                    "N Users (Concurrent)": run.n_users_concurrent,
                    "M Thread Turns (per user)": run.m_thread_turns_per_user,
                    "Total Turns": run.total_turns,
                    "Avg Turns": f"{run.avg_turns:.1f}",
                    "Avg First Latency (ms)": f"{run.avg_first_latency_ms:.0f}",
                    "95p Follow-up Latency (ms)": f"{run.p95_followup_latency_ms:.0f}",
                    "Total Throughput (Turns/s)": f"{run.total_throughput_turns_per_sec:.2f}",
                    "Avg CPU %": f"{run.avg_cpu_percent:.1f}",
                    "Avg Memory (GB)": f"{run.avg_memory_gb:.1f}",
                    "Error Rate %": f"{run.error_rate_percent:.1f}",
                    "Context Check (Pass/Fail)": run.context_check,
                    "Notes/Breaking Point": run.notes_breaking_point,
                    "Timestamp": run.timestamp,
                    "Duration (s)": f"{run.duration_seconds:.2f}",
                    "Bot Type": run.bot_type,
                    "Environment": run.environment,
                })

        logger.info(f"CSV table generated: {csv_path}")
        return csv_path

    def generate_markdown_table(self, filename: str | None = None) -> Path:
        """
        Generate Markdown table with all test runs.

        Parameters
        ----------
        filename : str, optional
            Output filename (auto-generated if not provided)

        Returns
        -------
        Path
            Path to generated Markdown file
        """
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"performance_metrics_{timestamp}.md"

        md_path = self.output_dir / filename

        with open(md_path, 'w') as f:
            # Header
            f.write("# Performance Test Metrics Table\n\n")
            f.write(f"**Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            f.write(f"**Total Test Runs**: {len(self.test_runs)}\n\n")

            # Main metrics table
            f.write("## Test Results\n\n")
            f.write("| ID | Scenario | N Users | M Turns | Total | Avg | First (ms) | 95p (ms) | Throughput | CPU % | Mem (GB) | Error % | Context | Notes |\n")
            f.write("|----|----------|---------|---------|-------|-----|------------|----------|------------|-------|----------|---------|---------|-------|\n")

            for run in self.test_runs:
                f.write(
                    f"| {run.test_run_id} "
                    f"| {run.scenario} "
                    f"| {run.n_users_concurrent} "
                    f"| {run.m_thread_turns_per_user} "
                    f"| {run.total_turns} "
                    f"| {run.avg_turns:.1f} "
                    f"| {run.avg_first_latency_ms:.0f} "
                    f"| {run.p95_followup_latency_ms:.0f} "
                    f"| {run.total_throughput_turns_per_sec:.2f} "
                    f"| {run.avg_cpu_percent:.1f} "
                    f"| {run.avg_memory_gb:.1f} "
                    f"| {run.error_rate_percent:.1f} "
                    f"| {run.context_check} "
                    f"| {run.notes_breaking_point} |\n"
                )

            # Analysis section
            f.write("\n## Analysis\n\n")

            # Find breaking points
            breaking_runs = [r for r in self.test_runs if "break" in r.notes_breaking_point.lower() or "fail" in r.context_check.lower()]
            if breaking_runs:
                f.write("### Breaking Points Detected\n\n")
                for run in breaking_runs:
                    f.write(f"- **{run.scenario}**: {run.notes_breaking_point}\n")

            # Performance summary
            passed_runs = [r for r in self.test_runs if r.context_check.upper() == "PASS"]
            f.write(f"\n### Summary\n\n")
            f.write(f"- Total Tests: {len(self.test_runs)}\n")
            f.write(f"- Passed: {len(passed_runs)} ({len(passed_runs)/len(self.test_runs)*100:.1f}%)\n")
            f.write(f"- Failed: {len(self.test_runs) - len(passed_runs)}\n")

        logger.info(f"Markdown table generated: {md_path}")
        return md_path

    def print_table(self):
        """Print formatted ASCII table to console."""
        if not self.test_runs:
            logger.info("No test runs to display")
            return

        print("\n" + "="*120)
        print("PERFORMANCE TEST METRICS TABLE")
        print("="*120)

        # Header
        print(f"{'ID':<4} {'Scenario':<25} {'Users':<6} {'Turns':<6} {'Total':<6} "
              f"{'First':<8} {'P95':<8} {'Thru':<6} {'Err%':<6} {'Check':<8} {'Notes':<30}")
        print("-"*120)

        # Rows
        for run in self.test_runs:
            print(
                f"{run.test_run_id:<4} "
                f"{run.scenario[:24]:<25} "
                f"{run.n_users_concurrent:<6} "
                f"{run.m_thread_turns_per_user:<6} "
                f"{run.total_turns:<6} "
                f"{run.avg_first_latency_ms:<8.0f} "
                f"{run.p95_followup_latency_ms:<8.0f} "
                f"{run.total_throughput_turns_per_sec:<6.2f} "
                f"{run.error_rate_percent:<6.1f} "
                f"{run.context_check:<8} "
                f"{run.notes_breaking_point[:29]:<30}"
            )

        print("="*120)
        print(f"Total Test Runs: {len(self.test_runs)}")
        print(f"Passed: {len([r for r in self.test_runs if r.context_check.upper() == 'PASS'])}")
        print("="*120 + "\n")


def convert_test_results_to_run(
    test_name: str,
    test_id: int,
    num_users: int,
    turns_per_user: int,
    successful_turns: int,
    failed_turns: int,
    latencies: list[float],
    duration: float,
    context_passed: bool = None,
    notes: str = "",
    cpu_percent: float = 0.0,
    memory_gb: float = 0.0,
    bot_type: str = "external_cs",
    environment: str = "dev",
    latencies_by_turn: dict[int, list[float]] = None,
) -> PerformanceTestRun:
    """
    Convert raw test results to structured PerformanceTestRun format.

    Parameters
    ----------
    test_name : str
        Test scenario name
    test_id : int
        Test run ID
    num_users : int
        Number of concurrent users
    turns_per_user : int
        Turns per user
    successful_turns : int
        Number of successful turns
    failed_turns : int
        Number of failed turns
    latencies : list[float]
        Latency measurements in seconds (all turns combined)
    duration : float
        Test duration in seconds
    context_passed : bool, optional
        Whether context check passed
    notes : str
        Additional notes
    cpu_percent : float
        Average CPU usage percentage
    memory_gb : float
        Average memory usage in GB
    bot_type : str
        Bot type (external_cs, ask_bt)
    environment : str
        Environment (dev, staging, prod)
    latencies_by_turn : dict[int, list[float]], optional
        Per-turn latency data (turn_number -> list of latencies).
        If provided, avg_first_latency_ms uses turn 1 data,
        and p95_followup_latency_ms uses turns 2+ data.

    Returns
    -------
    PerformanceTestRun
        Structured test run data
    """
    total_turns = successful_turns + failed_turns
    error_rate = (failed_turns / total_turns * 100) if total_turns > 0 else 0

    # Calculate latencies - separate first-turn vs follow-up if per-turn data available
    if latencies_by_turn:
        # First-turn latency: average of turn 1
        first_turn_latencies = latencies_by_turn.get(1, [])
        avg_first_latency_ms = (sum(first_turn_latencies) / len(first_turn_latencies) * 1000) if first_turn_latencies else 0

        # Follow-up latency: P95 of turns 2+
        followup_latencies = []
        for turn, lats in latencies_by_turn.items():
            if turn > 1:
                followup_latencies.extend(lats)

        if followup_latencies:
            followup_latencies_ms = sorted([l * 1000 for l in followup_latencies])
            p95_followup_latency_ms = followup_latencies_ms[int(len(followup_latencies_ms) * 0.95)]
        else:
            p95_followup_latency_ms = 0
    else:
        # Fallback: use all latencies for both metrics (legacy behavior)
        latencies_ms = [l * 1000 for l in latencies]
        avg_first_latency_ms = sum(latencies_ms) / len(latencies_ms) if latencies_ms else 0

        if latencies_ms:
            sorted_lat = sorted(latencies_ms)
            p95_followup_latency_ms = sorted_lat[int(len(sorted_lat) * 0.95)]
        else:
            p95_followup_latency_ms = 0

    # For breaking point detection, use P95 from all latencies
    latencies_ms = [l * 1000 for l in latencies]
    p95_all_latency_ms = sorted(latencies_ms)[int(len(latencies_ms) * 0.95)] if latencies_ms else 0

    # Throughput: total turns / duration
    throughput = total_turns / duration if duration > 0 else 0

    # Context check
    if context_passed is None:
        context_check = "N/A"
    elif context_passed:
        context_check = "Pass"
    else:
        context_check = "Fail"

    # Detect breaking point
    if error_rate >= 30:
        if not notes:
            notes = f"High error rate ({error_rate:.1f}%)"
    elif p95_all_latency_ms >= 15000:  # 15s
        if not notes:
            notes = f"High P95 latency ({p95_all_latency_ms/1000:.1f}s)"

    return PerformanceTestRun(
        test_run_id=test_id,
        scenario=test_name,
        n_users_concurrent=num_users,
        m_thread_turns_per_user=turns_per_user,
        total_turns=total_turns,
        avg_turns=total_turns / num_users if num_users > 0 else 0,
        avg_first_latency_ms=avg_first_latency_ms,
        p95_followup_latency_ms=p95_followup_latency_ms,
        total_throughput_turns_per_sec=throughput,
        avg_cpu_percent=cpu_percent,
        avg_memory_gb=memory_gb,
        error_rate_percent=error_rate,
        context_check=context_check,
        notes_breaking_point=notes,
        duration_seconds=duration,
        bot_type=bot_type,
        environment=environment,
    )
