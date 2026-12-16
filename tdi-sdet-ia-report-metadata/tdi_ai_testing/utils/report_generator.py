"""
Report Generator

Generates formatted reports from test results in various formats (JSON, HTML, Markdown).
"""

import json
from typing import Dict, Any, List
from datetime import datetime


try:
    from .chart_generator import ChartGenerator
    CHARTS_AVAILABLE = True
except ImportError:
    CHARTS_AVAILABLE = False

try:
    from .memory_analyzer import MemoryAnalyzer
    MEMORY_ANALYZER_AVAILABLE = True
except ImportError:
    MEMORY_ANALYZER_AVAILABLE = False


class ReportGenerator:
    """Generates test reports in various formats."""
    
    @staticmethod
    def generate_json_report(results: Dict[str, Any], filepath: str):
        """Generate JSON report."""
        with open(filepath, 'w') as f:
            json.dump(results, f, indent=2, default=str)
    
    @staticmethod
    def generate_text_summary(results: Dict[str, Any]) -> str:
        """Generate plain text summary."""
        lines = []
        lines.append("=" * 60)
        lines.append("TESTING RESULTS SUMMARY")
        lines.append("=" * 60)
        
        # Session info
        session = results.get("test_session", {})
        lines.append(f"\nTest Session: {session.get('start_time', 'N/A')}")
        lines.append(f"Agent ID: {session.get('agent_id', 'N/A')}")
        lines.append(f"Duration: {session.get('duration_seconds', 0):.2f}s")
        lines.append(f"Dimensions Tested: {', '.join(session.get('dimensions_tested', []))}")
        
        # Results by dimension
        for dimension, result in results.get("results", {}).items():
            lines.append(f"\n{'-' * 60}")
            lines.append(f"{dimension.upper().replace('_', ' ')}")
            lines.append(f"{'-' * 60}")
            
            if dimension == "load_performance":
                lines.extend(ReportGenerator._format_load_performance(result))
            else:
                lines.append(f"Status: {result.get('status', 'unknown')}")
        
        lines.append("\n" + "=" * 60)
        return "\n".join(lines)
    
    @staticmethod
    def _format_load_performance(result: Dict[str, Any]) -> List[str]:
        """Format load performance results."""
        lines = []
        
        metrics = result.get("metrics", {})
        mode = result.get('mode', 'N/A')
        
        lines.append(f"\nMode: {mode}")
        
        if mode == "sustained":
            lines.append(f"Duration: {result.get('duration_seconds', 0):.1f}s ({result.get('duration_seconds', 0)/3600:.2f} hours)")
            lines.append(f"Target Rate: {result.get('target_rate', 0):.2f} qps")
            lines.append(f"Actual Rate: {result.get('actual_rate', 0):.2f} qps")
            lines.append(f"Total Requests: {result.get('total_requests', 0)}")
        else:
            lines.append(f"Total Requests: {result.get('total_requests', 0)}")
        
        lines.append(f"Successful: {metrics.get('successful_requests', 0)} ({metrics.get('success_rate', 0):.1f}%)")
        lines.append(f"Failed: {metrics.get('failed_requests', 0)}")
        
        lines.append(f"\nLatency Metrics:")
        lines.append(f"  Min:    {metrics.get('min_latency', 0):.3f}s")
        lines.append(f"  Max:    {metrics.get('max_latency', 0):.3f}s")
        lines.append(f"  Mean:   {metrics.get('mean_latency', 0):.3f}s")
        lines.append(f"  Median: {metrics.get('median_latency', 0):.3f}s")
        lines.append(f"  P95:    {metrics.get('p95_latency', 0):.3f}s")
        lines.append(f"  P99:    {metrics.get('p99_latency', 0):.3f}s")
        lines.append(f"  StdDev: {metrics.get('stdev_latency', 0):.3f}s")
        
        lines.append(f"\nThroughput: {metrics.get('throughput', 0):.2f} requests/second")
        
        # Sustained test specific info
        if mode == "sustained":
            degradation = result.get("degradation_analysis", {})
            if degradation.get("status") == "analyzed":
                lines.append(f"\n🔍 Performance Degradation Analysis:")
                lines.append(f"  Latency Change: {degradation.get('latency_change_percent', 0):+.1f}%")
                lines.append(f"  Throughput Change: {degradation.get('throughput_change_percent', 0):+.1f}%")
                lines.append(f"  Success Rate Change: {degradation.get('success_rate_change_percent', 0):+.1f}%")
                lines.append(f"  {degradation.get('recommendation', '')}")
            
            resource_summary = result.get("resource_monitoring", {})
            if resource_summary.get("status") == "completed":
                process_mem = resource_summary.get("process_memory", {})
                lines.append(f"\n💾 Resource Usage:")
                lines.append(f"  Process Memory: {process_mem.get('min_mb', 0):.1f} - {process_mem.get('max_mb', 0):.1f} MB")
                lines.append(f"  Average Memory: {process_mem.get('avg_mb', 0):.1f} MB")
                lines.append(f"  Memory Growth: {process_mem.get('growth_mb', 0):.1f} MB")
                lines.append(f"  Growth Rate: {process_mem.get('growth_rate_mb_per_hour', 0):.2f} MB/hour")
                lines.append(f"  Memory Trend: {process_mem.get('trend', 0):+.1f}%")
                
                if process_mem.get("potential_leak", False):
                    lines.append(f"  ⚠️ WARNING: Potential memory leak detected!")
                
                # Python memory if available
                if "python_memory" in resource_summary:
                    py_mem = resource_summary["python_memory"]
                    lines.append(f"\n  Python Memory (tracemalloc):")
                    lines.append(f"    Current: {py_mem.get('avg_mb', 0):.1f} MB")
                    lines.append(f"    Peak: {py_mem.get('peak_mb', 0):.1f} MB")
                    lines.append(f"    Growth: {py_mem.get('growth_mb', 0):.1f} MB")
                
                # GC stats
                if "garbage_collection" in resource_summary:
                    gc_info = resource_summary["garbage_collection"]
                    lines.append(f"\n  Garbage Collection:")
                    lines.append(f"    Total Collections: {gc_info.get('total_collections', 0)}")
                    lines.append(f"    Collections/Hour: {gc_info.get('collections_per_hour', 0):.1f}")
                    lines.append(f"    Final Object Count: {gc_info.get('final_object_count', 0):,}")
                
                # Memory leak analysis
                if MEMORY_ANALYZER_AVAILABLE:
                    lines.append("")
                    mem_report = MemoryAnalyzer.generate_memory_report(resource_summary)
                    lines.append(mem_report)
        
        # Show sample errors if any
        sample_errors = metrics.get('sample_errors', [])
        if sample_errors:
            lines.append(f"\nSample Errors ({len(sample_errors)}):")
            for i, error in enumerate(sample_errors[:3], 1):
                lines.append(f"  {i}. {error[:100]}...")
        
        return lines
    
    @staticmethod
    def generate_markdown_report(results: Dict[str, Any]) -> str:
        """Generate Markdown report."""
        lines = []
        lines.append("# Testing Results Report")
        lines.append("")
        
        # Session info
        session = results.get("test_session", {})
        lines.append("## Test Session")
        lines.append("")
        lines.append(f"- **Start Time:** {session.get('start_time', 'N/A')}")
        lines.append(f"- **Agent ID:** {session.get('agent_id', 'N/A')}")
        lines.append(f"- **Duration:** {session.get('duration_seconds', 0):.2f}s")
        lines.append(f"- **Dimensions:** {', '.join(session.get('dimensions_tested', []))}")
        lines.append("")
        
        # Results by dimension
        for dimension, result in results.get("results", {}).items():
            lines.append(f"## {dimension.replace('_', ' ').title()}")
            lines.append("")
            
            if dimension == "load_performance":
                lines.extend(ReportGenerator._format_load_performance_md(result))
            else:
                lines.append(f"**Status:** {result.get('status', 'unknown')}")
            
            lines.append("")
        
        return "\n".join(lines)
    
    @staticmethod
    def _format_load_performance_md(result: Dict[str, Any]) -> List[str]:
        """Format load performance results as Markdown."""
        lines = []
        
        metrics = result.get("metrics", {})
        mode = result.get('mode', 'N/A')
        
        lines.append("### Summary")
        lines.append("")
        lines.append(f"- **Mode:** {mode}")
        
        if mode == "sustained":
            lines.append(f"- **Duration:** {result.get('duration_seconds', 0):.1f}s ({result.get('duration_seconds', 0)/3600:.2f} hours)")
            lines.append(f"- **Target Rate:** {result.get('target_rate', 0):.2f} qps")
            lines.append(f"- **Actual Rate:** {result.get('actual_rate', 0):.2f} qps")
        
        lines.append(f"- **Total Requests:** {result.get('total_requests', 0)}")
        lines.append(f"- **Success Rate:** {metrics.get('success_rate', 0):.1f}%")
        lines.append(f"- **Throughput:** {metrics.get('throughput', 0):.2f} req/s")
        lines.append("")
        
        lines.append("### Latency Metrics")
        lines.append("")
        lines.append("| Metric | Value |")
        lines.append("|--------|-------|")
        lines.append(f"| Min | {metrics.get('min_latency', 0):.3f}s |")
        lines.append(f"| Max | {metrics.get('max_latency', 0):.3f}s |")
        lines.append(f"| Mean | {metrics.get('mean_latency', 0):.3f}s |")
        lines.append(f"| Median | {metrics.get('median_latency', 0):.3f}s |")
        lines.append(f"| P95 | {metrics.get('p95_latency', 0):.3f}s |")
        lines.append(f"| P99 | {metrics.get('p99_latency', 0):.3f}s |")
        lines.append(f"| StdDev | {metrics.get('stdev_latency', 0):.3f}s |")
        lines.append("")
        
        # Sustained test specific sections
        if mode == "sustained":
            degradation = result.get("degradation_analysis", {})
            if degradation.get("status") == "analyzed":
                lines.append("### Performance Degradation Analysis")
                lines.append("")
                lines.append(f"- **Latency Change:** {degradation.get('latency_change_percent', 0):+.1f}%")
                lines.append(f"- **Throughput Change:** {degradation.get('throughput_change_percent', 0):+.1f}%")
                lines.append(f"- **Success Rate Change:** {degradation.get('success_rate_change_percent', 0):+.1f}%")
                lines.append(f"- **Assessment:** {degradation.get('recommendation', '')}")
                lines.append("")
            
            resource_summary = result.get("resource_monitoring", {})
            if resource_summary.get("status") == "completed":
                lines.append("### Resource Monitoring")
                lines.append("")
                cpu = resource_summary.get("cpu", {})
                process_mem = resource_summary.get("process_memory", {})
                
                lines.append("| Resource | Min | Max | Avg | Trend |")
                lines.append("|----------|-----|-----|-----|-------|")
                lines.append(f"| CPU % | {cpu.get('min', 0):.1f} | {cpu.get('max', 0):.1f} | {cpu.get('avg', 0):.1f} | {cpu.get('trend', 0):+.1f}% |")
                lines.append(f"| Memory MB | {process_mem.get('min_mb', 0):.1f} | {process_mem.get('max_mb', 0):.1f} | {process_mem.get('avg_mb', 0):.1f} | {process_mem.get('trend', 0):+.1f}% |")
                lines.append("")
                
                if process_mem.get("potential_leak", False):
                    lines.append("⚠️ **Warning:** Potential memory leak detected based on trend analysis!")
                    lines.append("")
        
        return lines
    
    @staticmethod
    def generate_html_report(results: Dict[str, Any], output_path: str = "report.html") -> str:
        """
        Generate interactive HTML report with charts.
        
        Args:
            results: Complete test results dictionary
            output_path: Path to save HTML file
            
        Returns:
            Path to generated HTML file
        """
        if not CHARTS_AVAILABLE:
            raise ImportError("Chart generator not available. HTML reports require chart_generator module.")
        
        chart_gen = ChartGenerator(results)
        return chart_gen.generate_html_dashboard(output_path)
