# Testing & HTML Report Generation Guide

## Overview

The testing framework automatically generates both **JSON** and **HTML reports** for every test run. HTML reports are interactive and can be opened directly in your browser for easy visualization of test results.

## Quick Start

### Method 1: Using the Convenience Script (Easiest)

```bash
# Navigate to the react_agent directory
cd ai-doc-chat/langgraph_agent/react_agent

# Run tests and auto-open HTML report in browser
./run_tests_and_view.sh --queries 50 --workers 5
```

The script will:
- ✅ Run the test
- ✅ Generate JSON report (raw data)
- ✅ Generate HTML report (interactive, with charts)
- ✅ Automatically open HTML in your default browser

### Method 2: Using Python CLI Directly

```bash
# Activate environment
source demo/bin/activate

# Run load test with auto-generated reports
python -m testing.cli load --num-queries 50 --workers 5

# Custom output name (generates both .json and .html)
python -m testing.cli load --num-queries 100 --workers 10 --output my_test.json
```

## Report Formats

Every test run generates:

1. **JSON Report** (`test_results_*.json`)
   - Raw test data
   - Useful for programmatic analysis
   - Contains detailed metrics and individual query results

2. **HTML Report** (`test_results_*.html`)
   - Interactive visualization
   - Charts for latency distribution and timeline
   - Performance summary cards
   - Detailed metrics table
   - Can be opened in any browser
   - No dependencies or server needed

### Optional Formats

Generate additional reports with `--format`:

```bash
# Generate Markdown report
python -m testing.cli load --num-queries 50 --format markdown

# Generate plain text report
python -m testing.cli load --num-queries 50 --format text
```

## Test Configuration Options

### Load Test Modes

**Concurrent (default)**
```bash
./run_tests_and_view.sh --mode concurrent --queries 50 --workers 5
```
Fires all queries simultaneously with specified workers

**Sequential**
```bash
./run_tests_and_view.sh --mode sequential --queries 50
```
Runs queries one at a time, useful for debugging

**Ramp-Up**
```bash
python -m testing.cli load --mode rampup --num-queries 100 --workers 20
```
Gradually increases load over time

### Output File Naming

```bash
# Default naming (auto-timestamped)
python -m testing.cli load --num-queries 50
# Generates: test_results_20260204_153022.json + .html

# Custom naming
./run_tests_and_view.sh --queries 50 --name baseline_test
# Generates: baseline_test.json + baseline_test.html
```

## Example Workflows

### Baseline Testing
```bash
cd ai-doc-chat/langgraph_agent/react_agent
./run_tests_and_view.sh --queries 50 --workers 5 --name baseline
```

### Stress Testing
```bash
./run_tests_and_view.sh --mode concurrent --queries 200 --workers 20 --name stress_test
```

### Sequential Debugging
```bash
./run_tests_and_view.sh --mode sequential --queries 10 --no-browser
# Open HTML report manually after completion
```

### Comparing Results

1. Run first test: `./run_tests_and_view.sh --queries 50 --name test_v1`
2. Run second test: `./run_tests_and_view.sh --queries 50 --name test_v2`
3. Open `test_v1.html` and `test_v2.html` side-by-side in browser to compare

## HTML Report Features

### Visual Components

1. **Summary Cards**
   - Total Requests
   - Success Rate
   - Mean Latency
   - Throughput

2. **Interactive Charts**
   - Latency Distribution Histogram
   - Request Timeline (latency over time)

3. **Detailed Metrics Table**
   - Min/Max/Mean/Median/P95/P99 latencies
   - Standard deviation
   - Success/failure counts

4. **Individual Query Results**
   - Per-query latency
   - Response sizes
   - Timestamps
   - Success/failure status

### Viewing Reports

**Open in Browser:**
```bash
# macOS
open test_results.html

# Linux
xdg-open test_results.html

# Or just navigate to the file in your file explorer
```

**Via Python Web Server (for complex dashboards):**
```bash
python -m http.server 8000
# Then visit: http://localhost:8000/test_results.html
```

## Environment Setup

### First-time Setup

```bash
# Navigate to project
cd ai-doc-chat/langgraph_agent/react_agent

# Create virtual environment if not already done
python -m venv demo

# Activate it
source demo/bin/activate

# Install dependencies
pip install -r requirements.txt

# Set AWS credentials
export AWS_PROFILE=your-profile-name
```

### AWS Configuration

Tests require AWS credentials for Bedrock API access:

```bash
# Configure AWS profile
aws sso login --profile bt-regression-profile

# Set environment variable for tests
export AWS_PROFILE=bt-regression-profile

# Verify configuration
aws sts get-caller-identity --profile bt-regression-profile
```

## Troubleshooting

### HTML Report Not Generated

**Issue:** Only JSON report created, no HTML file

**Solutions:**
1. Check if `chart_generator` module is available
2. Verify Chart.js CDN is accessible (internet connection required)
3. Try with `--format markdown` to check if report generation works at all

### Report Won't Open in Browser

```bash
# Check if file exists
ls -lh test_results_*.html

# Get full file path
pwd
# Then open: file:///full/path/to/test_results.html
```

### Test Fails with AWS Errors

```bash
# Refresh AWS credentials
aws sso login --profile bt-regression-profile

# Verify credentials are valid
aws sts get-caller-identity

# Check IAM permissions for Bedrock
aws iam get-user
```

## File Locations

All reports are saved in the current working directory when test runs:

```
ai-doc-chat/langgraph_agent/react_agent/
├── test_results_20260204_*.json          # JSON reports
├── test_results_20260204_*.html          # HTML reports
├── baseline.json                          # Custom named reports
├── baseline.html
└── run_tests_and_view.sh                 # Test runner script
```

## Advanced Usage

### Programmatic API

```python
from testing.test_runner import TestRunner
from graph import compiled_graph

# Create runner
runner = TestRunner(compiled_graph)

# Run test
results = await runner.run_load_test(
    num_queries=100,
    workers=10,
    mode="concurrent"
)

# Generate reports
runner.save_report("my_test.json", format="json")
runner.save_report("my_test.html", format="html")
runner.save_report("my_test.md", format="markdown")
```

### Custom Report Generation

```python
from testing.utils.report_generator import ReportGenerator
import json

# Load existing results
with open("test_results.json") as f:
    results = json.load(f)

# Generate reports in multiple formats
ReportGenerator.generate_json_report(results, "report.json")
ReportGenerator.generate_html_report(results, "report.html")
markdown_text = ReportGenerator.generate_markdown_report(results)
text_summary = ReportGenerator.generate_text_summary(results)
```

## Performance Metrics Explained

| Metric | Description |
|--------|-------------|
| **Throughput** | Requests processed per second (req/s) |
| **Mean Latency** | Average response time across all requests |
| **P95 Latency** | 95th percentile - 95% of requests are faster than this |
| **P99 Latency** | 99th percentile - 99% of requests are faster than this |
| **Success Rate** | Percentage of requests that completed successfully |
| **Stdev** | Standard deviation - measure of consistency |

## Tips & Best Practices

1. **Run multiple tests** for consistent baseline data
2. **Use descriptive names** for test outputs (e.g., `baseline_50q_5w.html`)
3. **Compare against baseline** when testing optimizations
4. **Check both JSON and HTML** - JSON for detailed analysis, HTML for quick overview
5. **Keep report files** for historical comparison and trending

## Support

For issues or questions about testing:
- Check the `CHANGES.md` file for recent updates
- Review `testing/` directory for test implementation details
- Consult AWS CloudWatch for Bedrock API issues
