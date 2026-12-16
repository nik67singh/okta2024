"""
Memory Analysis Utilities

Analyzes memory profiling data to detect leaks and patterns.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class MemoryAnalyzer:
    """Analyze memory profiling data from test results."""
    
    @staticmethod
    def analyze_leak_pattern(snapshots: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Analyze snapshots to detect memory leak patterns.
        
        Returns:
            Dictionary with leak detection analysis
        """
        if len(snapshots) < 3:
            return {
                "status": "insufficient_data",
                "message": "Need at least 3 snapshots for leak analysis"
            }
        
        process_memory = [s['process_memory_mb'] for s in snapshots]
        elapsed_times = [s['elapsed_seconds'] for s in snapshots]
        
        # Calculate linear regression to detect consistent growth
        n = len(process_memory)
        sum_x = sum(elapsed_times)
        sum_y = sum(process_memory)
        sum_xy = sum(x * y for x, y in zip(elapsed_times, process_memory))
        sum_x2 = sum(x * x for x in elapsed_times)
        
        # Slope (memory growth rate per second)
        slope = (n * sum_xy - sum_x * sum_y) / (n * sum_x2 - sum_x * sum_x) if (n * sum_x2 - sum_x * sum_x) != 0 else 0
        
        # Convert to MB per hour
        growth_rate_mb_hour = slope * 3600
        
        # Calculate R-squared for trend strength
        mean_y = sum_y / n
        ss_tot = sum((y - mean_y) ** 2 for y in process_memory)
        ss_res = sum((process_memory[i] - (slope * elapsed_times[i] + (sum_y - slope * sum_x) / n)) ** 2 
                     for i in range(n))
        r_squared = 1 - (ss_res / ss_tot) if ss_tot != 0 else 0
        
        # Determine leak severity
        severity = "none"
        if abs(growth_rate_mb_hour) > 100 and r_squared > 0.7:
            severity = "critical"
        elif abs(growth_rate_mb_hour) > 50 and r_squared > 0.6:
            severity = "high"
        elif abs(growth_rate_mb_hour) > 20 and r_squared > 0.5:
            severity = "moderate"
        elif abs(growth_rate_mb_hour) > 5:
            severity = "low"
        
        return {
            "status": "analyzed",
            "growth_rate_mb_per_hour": growth_rate_mb_hour,
            "trend_strength": r_squared,
            "severity": severity,
            "total_growth_mb": process_memory[-1] - process_memory[0],
            "projected_24h_growth_mb": growth_rate_mb_hour * 24,
            "is_leak_detected": severity in ["moderate", "high", "critical"],
            "recommendation": MemoryAnalyzer._get_recommendation(severity, growth_rate_mb_hour)
        }
    
    @staticmethod
    def _get_recommendation(severity: str, growth_rate: float) -> str:
        """Get recommendation based on leak severity."""
        if severity == "critical":
            return (
                f"CRITICAL: Memory growing at {growth_rate:.1f} MB/hour. "
                "Investigate immediately - likely memory leak. Check for unclosed connections, "
                "growing caches, or object accumulation."
            )
        elif severity == "high":
            return (
                f"HIGH: Significant memory growth detected ({growth_rate:.1f} MB/hour). "
                "Review code for potential leaks, especially in long-running operations."
            )
        elif severity == "moderate":
            return (
                f"MODERATE: Noticeable memory growth ({growth_rate:.1f} MB/hour). "
                "Monitor in production. Consider implementing memory limits or periodic restarts."
            )
        elif severity == "low":
            return (
                f"LOW: Minor memory growth ({growth_rate:.1f} MB/hour). "
                "This may be normal for the workload, but continue monitoring."
            )
        else:
            return "No significant memory leak detected. Memory usage is stable."
    
    @staticmethod
    def analyze_gc_pattern(snapshots: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Analyze garbage collection patterns.
        
        Returns:
            Dictionary with GC analysis
        """
        if not snapshots:
            return {"status": "no_data"}
        
        gc_object_counts = [s.get('gc_objects', 0) for s in snapshots]
        
        if not any(gc_object_counts):
            return {"status": "gc_data_unavailable"}
        
        avg_objects = sum(gc_object_counts) / len(gc_object_counts)
        max_objects = max(gc_object_counts)
        min_objects = min(gc_object_counts)
        
        # Check for object accumulation
        object_growth = gc_object_counts[-1] - gc_object_counts[0]
        object_growth_rate = (object_growth / gc_object_counts[0] * 100) if gc_object_counts[0] > 0 else 0
        
        return {
            "status": "analyzed",
            "avg_object_count": int(avg_objects),
            "max_object_count": max_objects,
            "min_object_count": min_objects,
            "object_growth": object_growth,
            "object_growth_rate_percent": object_growth_rate,
            "potential_accumulation": object_growth_rate > 20,  # More than 20% growth
            "recommendation": (
                f"Object count grew by {object_growth_rate:.1f}%. "
                f"{'Consider reviewing object lifecycle management.' if object_growth_rate > 20 else 'Normal behavior.'}"
            )
        }
    
    @staticmethod
    def generate_memory_report(resource_summary: Dict[str, Any]) -> str:
        """
        Generate a human-readable memory analysis report.
        
        Args:
            resource_summary: Resource monitoring summary from ResourceMonitor
        
        Returns:
            Formatted text report
        """
        if resource_summary.get('status') != 'completed':
            return "No memory profiling data available."
        
        snapshots = resource_summary.get('snapshots', [])
        if not snapshots:
            return "No snapshots collected."
        
        leak_analysis = MemoryAnalyzer.analyze_leak_pattern(snapshots)
        gc_analysis = MemoryAnalyzer.analyze_gc_pattern(snapshots)
        
        process_mem = resource_summary.get('process_memory', {})
        
        lines = [
            "=" * 60,
            "MEMORY PROFILING REPORT",
            "=" * 60,
            "",
            f"Duration: {resource_summary.get('duration_seconds', 0) / 60:.1f} minutes",
            f"Snapshots: {resource_summary.get('snapshot_count', 0)}",
            f"Baseline Memory: {resource_summary.get('baseline_memory_mb', 0):.1f} MB",
            "",
            "Process Memory:",
            f"  Min:     {process_mem.get('min_mb', 0):.1f} MB",
            f"  Max:     {process_mem.get('max_mb', 0):.1f} MB",
            f"  Average: {process_mem.get('avg_mb', 0):.1f} MB",
            f"  Growth:  {process_mem.get('growth_mb', 0):.1f} MB",
            f"  Rate:    {process_mem.get('growth_rate_mb_per_hour', 0):.2f} MB/hour",
            "",
        ]
        
        # Python memory (if available)
        if 'python_memory' in resource_summary:
            py_mem = resource_summary['python_memory']
            lines.extend([
                "Python Memory (tracemalloc):",
                f"  Min:     {py_mem.get('min_mb', 0):.1f} MB",
                f"  Max:     {py_mem.get('max_mb', 0):.1f} MB",
                f"  Average: {py_mem.get('avg_mb', 0):.1f} MB",
                f"  Peak:    {py_mem.get('peak_mb', 0):.1f} MB",
                f"  Growth:  {py_mem.get('growth_mb', 0):.1f} MB",
                "",
            ])
        
        # Leak detection
        if leak_analysis.get('status') == 'analyzed':
            severity = leak_analysis.get('severity', 'none').upper()
            lines.extend([
                f"Memory Leak Detection: {severity}",
                f"  Growth Rate: {leak_analysis.get('growth_rate_mb_per_hour', 0):.2f} MB/hour",
                f"  Trend Strength (R²): {leak_analysis.get('trend_strength', 0):.3f}",
                f"  24h Projection: {leak_analysis.get('projected_24h_growth_mb', 0):.1f} MB",
                f"  Leak Detected: {'YES' if leak_analysis.get('is_leak_detected') else 'NO'}",
                "",
                f"Recommendation:",
                f"  {leak_analysis.get('recommendation', 'N/A')}",
                "",
            ])
        
        # GC analysis
        if gc_analysis.get('status') == 'analyzed':
            gc_info = resource_summary.get('garbage_collection', {})
            lines.extend([
                "Garbage Collection:",
                f"  Total Collections: {gc_info.get('total_collections', 0)}",
                f"  Collections/Hour: {gc_info.get('collections_per_hour', 0):.1f}",
                f"  Object Count: {gc_analysis.get('avg_object_count', 0):,}",
                f"  Object Growth: {gc_analysis.get('object_growth_rate_percent', 0):.1f}%",
                "",
            ])
        
        lines.append("=" * 60)
        
        return "\n".join(lines)
