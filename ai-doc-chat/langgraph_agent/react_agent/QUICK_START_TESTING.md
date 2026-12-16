# Quick Reference: Running Tests with HTML Reports

## TL;DR - Get Started in 30 Seconds

```bash
cd ai-doc-chat/langgraph_agent/react_agent
./run_tests_and_view.sh
```

Done! HTML report opens in your browser automatically.

---

## Common Commands

### Basic Test (50 queries, 5 workers)
```bash
./run_tests_and_view.sh
```

### More Queries
```bash
./run_tests_and_view.sh --queries 100
```

### More Workers (Higher Concurrency)
```bash
./run_tests_and_view.sh --queries 100 --workers 20
```

### Sequential Test (One at a Time)
```bash
./run_tests_and_view.sh --mode sequential --queries 50
```

### With Custom Name
```bash
./run_tests_and_view.sh --queries 100 --workers 10 --name my_benchmark
```

### Don't Auto-Open Browser
```bash
./run_tests_and_view.sh --no-browser
# Open generated HTML file manually
```

---

## Using Python CLI Directly

```bash
# Activate environment first
source demo/bin/activate

# Run test (auto-generates JSON + HTML)
python -m testing.cli load --num-queries 50 --workers 5

# Custom output name
python -m testing.cli load --num-queries 100 --output benchmark.json

# All available commands
python -m testing.cli --help
```

---

## What Gets Generated

```
my_test.json        ← Raw data for analysis
my_test.html        ← Interactive report (open in browser)
```

---

## Environment Setup (One Time)

```bash
# Setup AWS
aws sso login --profile bt-regression-profile
export AWS_PROFILE=bt-regression-profile

# Or add to ~/.zshrc or ~/.bashrc to persist:
export AWS_PROFILE=bt-regression-profile
```

---

## Viewing Reports

### Automatic (Recommended)
```bash
./run_tests_and_view.sh
# Opens in default browser automatically
```

### Manual
```bash
# Find the HTML file
ls -t test_results_*.html | head -1

# Open it
open test_results_20260204_*.html  # macOS
xdg-open test_results_*.html       # Linux
```

### Via Web Server
```bash
python -m http.server 8000
# Visit: http://localhost:8000/test_results_*.html
```

---

## Comparing Results

1. Run first test: `./run_tests_and_view.sh --name test_v1`
2. Run second test: `./run_tests_and_view.sh --name test_v2`
3. Open both in browser tabs to compare side-by-side

---

## Report Contents

Each HTML report includes:

📊 **Summary Cards**
- Total Requests
- Success Rate %
- Mean Latency (seconds)
- Throughput (requests/second)

📈 **Interactive Charts**
- Latency distribution histogram
- Request timeline (latency over time)

📋 **Detailed Tables**
- Latency metrics (min, max, mean, median, p95, p99)
- Individual query results
- Test configuration info

---

## Test Modes

| Mode | Use Case | Command |
|------|----------|---------|
| `concurrent` | Normal load testing | `--mode concurrent` (default) |
| `sequential` | Debugging, single query at a time | `--mode sequential` |
| `rampup` | Gradually increasing load | `--mode rampup` |
| `sustained` | Long-running stability test | `--mode sustained` |

---

## Troubleshooting

**HTML report not generated?**
```bash
# Check if file exists
ls -lh test_results_*.html

# Try with markdown format to debug
python -m testing.cli load --format markdown
```

**Test fails with AWS errors?**
```bash
# Refresh credentials
aws sso login --profile bt-regression-profile

# Verify
aws sts get-caller-identity
```

**Browser won't open?**
```bash
# Use --no-browser and open manually
./run_tests_and_view.sh --no-browser

# Find the file
ls -t test_results_*.html | head -1

# Open it manually in your editor or browser
```

---

## Files You Need to Know

```
react_agent/
├── run_tests_and_view.sh     ← Main test runner (use this!)
├── TESTING_GUIDE.md          ← Full documentation
├── HTML_REPORTS_SETUP.md     ← Setup instructions
├── testing/cli.py            ← CLI implementation
├── test_results_*.json       ← Generated JSON reports
└── test_results_*.html       ← Generated HTML reports (view in browser)
```

---

## Default Behavior

Every test now **automatically creates both**:
- ✅ JSON file (for data analysis)
- ✅ HTML file (for visual viewing)

No need to do anything special - just run the test and view the results!

---

For more details, see: `TESTING_GUIDE.md`
