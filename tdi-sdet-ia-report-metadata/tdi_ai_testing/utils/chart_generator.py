"""
Chart Generator for Testing Reports

Generates visualizations for test metrics using plotly for interactive charts.
"""

import json
from typing import Dict, Any, List, Optional
from datetime import datetime
import statistics


class ChartGenerator:
    """Generate interactive charts for test results."""
    
    def __init__(self, results: Dict[str, Any]):
        """
        Initialize chart generator.
        
        Args:
            results: Test results dictionary
        """
        self.results = results
        self.session = results.get("test_session", {})
    
    def generate_html_dashboard(self, output_path: str = "report.html"):
        """
        Generate comprehensive HTML dashboard with all charts.
        
        Args:
            output_path: Path to save HTML file
        """
        html = self._generate_html_header()
        
        # Add charts for each dimension
        if "load_performance" in self.results.get("results", {}):
            html += self._generate_load_performance_section()
        
        html += self._generate_html_footer()
        
        # Save to file
        with open(output_path, 'w') as f:
            f.write(html)
        
        return output_path
    
    def _generate_html_header(self) -> str:
        """Generate HTML header with styles and scripts."""
        start_time = self.session.get("start_time", "Unknown")
        agent_id = self.session.get("agent_id", "Unknown")
        duration = self.session.get("duration_seconds", 0)
        
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Testing Report - Agent {agent_id}</title>
    <script src="https://cdn.plot.ly/plotly-2.27.0.min.js"></script>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
            margin: 0;
            padding: 20px;
            background: #f5f5f5;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
            background: white;
            padding: 30px;
            border-radius: 10px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        h1 {{
            color: #2c3e50;
            border-bottom: 3px solid #3498db;
            padding-bottom: 10px;
            margin-bottom: 20px;
        }}
        h2 {{
            color: #34495e;
            margin-top: 40px;
            border-left: 4px solid #3498db;
            padding-left: 15px;
        }}
        .summary {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin: 30px 0;
        }}
        .metric {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
            border-radius: 8px;
            text-align: center;
        }}
        .metric.success {{
            background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%);
        }}
        .metric.warning {{
            background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
        }}
        .metric-value {{
            font-size: 32px;
            font-weight: bold;
            margin: 10px 0;
        }}
        .metric-label {{
            font-size: 14px;
            opacity: 0.9;
            text-transform: uppercase;
            letter-spacing: 1px;
        }}
        .chart {{
            margin: 30px 0;
            background: white;
            padding: 20px;
            border-radius: 8px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        }}
        .timestamp {{
            color: #7f8c8d;
            font-size: 14px;
            margin: 10px 0;
        }}
        .badge {{
            display: inline-block;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 600;
            margin: 0 5px;
        }}
        .badge.success {{ background: #2ecc71; color: white; }}
        .badge.error {{ background: #e74c3c; color: white; }}
        .badge.info {{ background: #3498db; color: white; }}
        .warning-box {{
            background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
            color: white;
            padding: 20px;
            border-radius: 8px;
            margin: 20px 0;
            border-left: 5px solid #c0392b;
        }}
        .warning-box h3 {{
            margin-top: 0;
            color: white;
            font-size: 18px;
        }}
        .warning-box ul {{
            margin: 10px 0;
            padding-left: 20px;
        }}
        .info-box {{
            background: #e8f4f8;
            color: #2c3e50;
            padding: 20px;
            border-radius: 8px;
            margin: 20px 0;
            border-left: 5px solid #3498db;
        }}
        .info-box h3 {{
            margin-top: 0;
            color: #2c3e50;
            font-size: 18px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>🧪 React Agent Testing Report</h1>
        <div class="timestamp">
            <strong>Start Time:</strong> {start_time}<br>
            <strong>Agent ID:</strong> {agent_id}<br>
            <strong>Duration:</strong> {duration:.2f}s
        </div>
"""
    
    def _generate_load_performance_section(self) -> str:
        """Generate load performance charts section."""
        load_results = self.results["results"]["load_performance"]
        metrics = load_results.get("metrics", {})
        individual_results = load_results.get("individual_results", [])
        
        # Summary metrics
        total_requests = metrics.get("total_requests", 0)
        successful = metrics.get("successful_requests", 0)
        failed = metrics.get("failed_requests", 0)
        success_rate = metrics.get("success_rate", 0)
        throughput = metrics.get("throughput", 0)
        mean_latency = metrics.get("mean_latency", 0)
        
        html = f"""
        <h2>📊 Load & Performance Testing</h2>
        
        <div class="summary">
            <div class="metric info">
                <div class="metric-label">Total Requests</div>
                <div class="metric-value">{total_requests}</div>
            </div>
            <div class="metric {'success' if success_rate > 80 else 'warning'}">
                <div class="metric-label">Success Rate</div>
                <div class="metric-value">{success_rate:.1f}%</div>
            </div>
            <div class="metric">
                <div class="metric-label">Throughput</div>
                <div class="metric-value">{throughput:.1f}</div>
                <div style="font-size: 12px;">req/s</div>
            </div>
            <div class="metric">
                <div class="metric-label">Mean Latency</div>
                <div class="metric-value">{mean_latency:.2f}s</div>
            </div>
        </div>
"""
        
        # Add memory warning if present
        resource_summary = load_results.get("resource_monitoring", {})
        if resource_summary.get("status") == "completed":
            process_mem = resource_summary.get("process_memory", {})
            if process_mem.get("potential_leak", False):
                memory_trend = process_mem.get("trend", 0)
                min_mb = process_mem.get("min_mb", 0)
                max_mb = process_mem.get("max_mb", 0)
                html += f"""
        <div class="warning-box">
            <h3>⚠️ Potential Memory Leak Detected</h3>
            <p><strong>Memory Growth: {memory_trend:+.1f}%</strong> (from {min_mb:.1f} MB to {max_mb:.1f} MB)</p>
            <p>The test detected significant memory growth that may indicate a memory leak. This could cause issues in long-running production deployments.</p>
            <p><strong>Recommendations:</strong></p>
            <ul>
                <li>Review agent cache size limits (currently growing unbounded)</li>
                <li>Implement LRU eviction for cached agents</li>
                <li>Check for circular references in LangSmith traces</li>
                <li>Monitor MCP connection cleanup</li>
                <li>Consider periodic garbage collection in production</li>
            </ul>
        </div>
"""
            else:
                memory_trend = process_mem.get("trend", 0)
                min_mb = process_mem.get("min_mb", 0)
                max_mb = process_mem.get("max_mb", 0)
                html += f"""
        <div class="info-box">
            <h3>💾 Resource Usage</h3>
            <p><strong>Process Memory:</strong> {min_mb:.1f} MB → {max_mb:.1f} MB ({memory_trend:+.1f}%)</p>
            <p>Memory usage is within acceptable limits. No significant leak detected.</p>
        </div>
"""
        
        # Generate charts
        html += self._generate_latency_distribution_chart(metrics)
        html += self._generate_latency_percentiles_chart(metrics)
        
        if individual_results:
            html += self._generate_timeline_chart(individual_results)
            html += self._generate_success_failure_chart(individual_results)
        
        return html
    
    def _generate_latency_distribution_chart(self, metrics: Dict) -> str:
        """Generate latency distribution box plot."""
        chart_id = "latency-box"
        
        min_lat = metrics.get("min_latency", 0)
        max_lat = metrics.get("max_latency", 0)
        mean_lat = metrics.get("mean_latency", 0)
        median_lat = metrics.get("median_latency", 0)
        
        # Create box plot data
        data = {
            "y": [min_lat, median_lat, mean_lat, median_lat, max_lat],
            "type": "box",
            "name": "Latency Distribution",
            "marker": {"color": "#3498db"}
        }
        
        layout = {
            "title": "Latency Distribution",
            "yaxis": {"title": "Latency (seconds)"},
            "height": 400
        }
        
        return f"""
        <div class="chart">
            <div id="{chart_id}"></div>
            <script>
                Plotly.newPlot('{chart_id}', [{json.dumps(data)}], {json.dumps(layout)}, {{responsive: true}});
            </script>
        </div>
"""
    
    def _generate_latency_percentiles_chart(self, metrics: Dict) -> str:
        """Generate latency percentiles bar chart."""
        chart_id = "latency-percentiles"
        
        percentiles = {
            "Min": metrics.get("min_latency", 0),
            "Median": metrics.get("median_latency", 0),
            "Mean": metrics.get("mean_latency", 0),
            "P95": metrics.get("p95_latency", 0),
            "P99": metrics.get("p99_latency", 0),
            "Max": metrics.get("max_latency", 0)
        }
        
        data = {
            "x": list(percentiles.keys()),
            "y": list(percentiles.values()),
            "type": "bar",
            "marker": {
                "color": ["#3498db", "#2ecc71", "#f39c12", "#e74c3c", "#9b59b6", "#c0392b"]
            }
        }
        
        layout = {
            "title": "Latency Percentiles",
            "xaxis": {"title": "Metric"},
            "yaxis": {"title": "Latency (seconds)"},
            "height": 400
        }
        
        return f"""
        <div class="chart">
            <div id="{chart_id}"></div>
            <script>
                Plotly.newPlot('{chart_id}', [{json.dumps(data)}], {json.dumps(layout)}, {{responsive: true}});
            </script>
        </div>
"""
    
    def _generate_timeline_chart(self, individual_results: List[Dict]) -> str:
        """Generate query timeline scatter plot."""
        chart_id = "timeline"
        
        # Extract data
        timestamps = []
        latencies = []
        colors = []
        hover_texts = []
        
        for result in individual_results:
            timestamps.append(result.get("timestamp", ""))
            latencies.append(result.get("latency", 0))
            colors.append("#2ecc71" if result.get("success") else "#e74c3c")
            
            status = "✓ Success" if result.get("success") else "✗ Failed"
            query = result.get("query", "Unknown")[:50]
            hover_texts.append(f"{status}<br>Query: {query}<br>Latency: {result.get('latency', 0):.3f}s")
        
        data = {
            "x": timestamps,
            "y": latencies,
            "mode": "markers",
            "type": "scatter",
            "marker": {
                "size": 10,
                "color": colors
            },
            "text": hover_texts,
            "hovertemplate": "%{text}<extra></extra>"
        }
        
        layout = {
            "title": "Query Timeline",
            "xaxis": {"title": "Time"},
            "yaxis": {"title": "Latency (seconds)"},
            "height": 400
        }
        
        return f"""
        <div class="chart">
            <div id="{chart_id}"></div>
            <script>
                Plotly.newPlot('{chart_id}', [{json.dumps(data)}], {json.dumps(layout)}, {{responsive: true}});
            </script>
        </div>
"""
    
    def _generate_success_failure_chart(self, individual_results: List[Dict]) -> str:
        """Generate success/failure pie chart."""
        chart_id = "success-pie"
        
        successful = sum(1 for r in individual_results if r.get("success"))
        failed = len(individual_results) - successful
        
        data = {
            "values": [successful, failed],
            "labels": ["Successful", "Failed"],
            "type": "pie",
            "marker": {
                "colors": ["#2ecc71", "#e74c3c"]
            },
            "hole": 0.4
        }
        
        layout = {
            "title": "Success vs Failure Rate",
            "height": 400
        }
        
        return f"""
        <div class="chart">
            <div id="{chart_id}"></div>
            <script>
                Plotly.newPlot('{chart_id}', [{json.dumps(data)}], {json.dumps(layout)}, {{responsive: true}});
            </script>
        </div>
"""
    
    def _generate_html_footer(self) -> str:
        """Generate HTML footer."""
        return """
    </div>
    <script>
        // Make all charts responsive
        window.addEventListener('resize', function() {
            Plotly.Plots.resize(document.querySelectorAll('.chart > div'));
        });
    </script>
</body>
</html>
"""


def generate_comparison_chart(results_files: List[str], output_path: str = "comparison.html"):
    """
    Generate comparison chart from multiple test results.
    
    Args:
        results_files: List of JSON result file paths
        output_path: Output HTML file path
    """
    all_results = []
    
    for file_path in results_files:
        with open(file_path, 'r') as f:
            all_results.append(json.load(f))
    
    # Generate comparison HTML
    html = _generate_comparison_html(all_results)
    
    with open(output_path, 'w') as f:
        f.write(html)
    
    return output_path


def _generate_comparison_html(all_results: List[Dict]) -> str:
    """Generate HTML for comparing multiple test runs."""
    # Extract comparison data
    labels = []
    throughputs = []
    success_rates = []
    mean_latencies = []
    
    for i, result in enumerate(all_results):
        session = result.get("test_session", {})
        load_results = result.get("results", {}).get("load_performance", {})
        metrics = load_results.get("metrics", {})
        
        mode = load_results.get("mode", "unknown")
        start_time = session.get("start_time", "")[:19]
        labels.append(f"{mode}<br>{start_time}")
        
        throughputs.append(metrics.get("throughput", 0))
        success_rates.append(metrics.get("success_rate", 0))
        mean_latencies.append(metrics.get("mean_latency", 0))
    
    # Generate charts
    throughput_chart = {
        "x": labels,
        "y": throughputs,
        "type": "bar",
        "name": "Throughput",
        "marker": {"color": "#3498db"}
    }
    
    success_chart = {
        "x": labels,
        "y": success_rates,
        "type": "bar",
        "name": "Success Rate",
        "marker": {"color": "#2ecc71"}
    }
    
    latency_chart = {
        "x": labels,
        "y": mean_latencies,
        "type": "bar",
        "name": "Mean Latency",
        "marker": {"color": "#e74c3c"}
    }
    
    return f"""<!DOCTYPE html>
<html>
<head>
    <title>Test Comparison</title>
    <script src="https://cdn.plot.ly/plotly-2.27.0.min.js"></script>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; }}
        .chart {{ margin: 30px 0; }}
        h1 {{ color: #2c3e50; }}
    </style>
</head>
<body>
    <h1>Test Results Comparison</h1>
    
    <div class="chart">
        <div id="throughput"></div>
        <script>
            Plotly.newPlot('throughput', [{json.dumps(throughput_chart)}], 
                {{title: 'Throughput Comparison', yaxis: {{title: 'Requests/Second'}}}});
        </script>
    </div>
    
    <div class="chart">
        <div id="success"></div>
        <script>
            Plotly.newPlot('success', [{json.dumps(success_chart)}], 
                {{title: 'Success Rate Comparison', yaxis: {{title: 'Percentage'}}}});
        </script>
    </div>
    
    <div class="chart">
        <div id="latency"></div>
        <script>
            Plotly.newPlot('latency', [{json.dumps(latency_chart)}], 
                {{title: 'Mean Latency Comparison', yaxis: {{title: 'Seconds'}}}});
        </script>
    </div>
</body>
</html>
"""
