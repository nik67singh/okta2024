"""
Metrics Collector

Utilities for collecting and calculating performance metrics.
"""

import statistics
from typing import List, Dict, Any
from dataclasses import dataclass


@dataclass
class PerformanceMetrics:
    """Container for performance metrics."""
    total_requests: int
    successful_requests: int
    failed_requests: int
    success_rate: float
    min_latency: float
    max_latency: float
    mean_latency: float
    median_latency: float
    p95_latency: float
    p99_latency: float
    stdev_latency: float
    throughput: float
    total_duration: float


class MetricsCollector:
    """Collects and calculates metrics from test results."""
    
    @staticmethod
    def calculate_latency_metrics(latencies: List[float]) -> Dict[str, float]:
        """Calculate latency statistics."""
        if not latencies:
            return {
                "min": 0,
                "max": 0,
                "mean": 0,
                "median": 0,
                "p95": 0,
                "p99": 0,
                "stdev": 0
            }
        
        sorted_latencies = sorted(latencies)
        
        return {
            "min": min(latencies),
            "max": max(latencies),
            "mean": statistics.mean(latencies),
            "median": statistics.median(latencies),
            "p95": sorted_latencies[int(len(sorted_latencies) * 0.95)],
            "p99": sorted_latencies[int(len(sorted_latencies) * 0.99)],
            "stdev": statistics.stdev(latencies) if len(latencies) > 1 else 0
        }
    
    @staticmethod
    def calculate_success_rate(successful: int, total: int) -> float:
        """Calculate success rate percentage."""
        if total == 0:
            return 0.0
        return (successful / total) * 100
    
    @staticmethod
    def calculate_throughput(total_requests: int, duration: float) -> float:
        """Calculate requests per second."""
        if duration == 0:
            return 0.0
        return total_requests / duration
    
    @staticmethod
    def format_latency(seconds: float) -> str:
        """Format latency for display."""
        if seconds < 1:
            return f"{seconds * 1000:.0f}ms"
        return f"{seconds:.2f}s"
    
    @staticmethod
    def format_throughput(rps: float) -> str:
        """Format throughput for display."""
        return f"{rps:.2f} req/s"
