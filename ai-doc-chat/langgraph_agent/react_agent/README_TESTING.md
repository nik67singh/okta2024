# 📊 Testing & HTML Reports - Complete Setup

## ✅ Setup Complete!

You now have automatic HTML report generation for all tests. Every test run creates both JSON (raw data) and HTML (interactive visualization).

---

## 🚀 Get Started (30 Seconds)

```bash
cd ai-doc-chat/langgraph_agent/react_agent
./run_tests_and_view.sh
```

That's it! The HTML report opens automatically in your browser.

---

## 📚 Documentation Files

| File | Purpose | Read When |
|------|---------|-----------|
| **SETUP_COMPLETE.txt** | Overview of all changes and quick start | First thing - explains everything |
| **QUICK_START_TESTING.md** | Quick reference card with common commands | You want to run a test quickly |
| **TESTING_GUIDE.md** | Comprehensive documentation with examples | You need detailed instructions |
| **HTML_REPORTS_SETUP.md** | Feature overview and setup details | You want to understand the setup |

---

## 🎯 Common Tasks

### Run a Test
```bash
./run_tests_and_view.sh --queries 50 --workers 5
```

### Run With Custom Name
```bash
./run_tests_and_view.sh --queries 100 --name baseline_v2
```

### Use Python CLI Directly
```bash
python -m testing.cli load --num-queries 50 --workers 5
```

### View Test Reports
```bash
# JSON report
open results.json

# HTML report (auto-opens in browser)
open results.html
```

---

## 📋 What Gets Created

Every test generates:

```
test_results_20260204_*.json   ← Raw data (for analysis)
test_results_20260204_*.html   ← Interactive report (browser view) ✨
```

---

## 📁 Files Modified/Created

**Created:**
- ✅ `run_tests_and_view.sh` - Convenient test runner with auto-browser
- ✅ `TESTING_GUIDE.md` - Complete documentation
- ✅ `HTML_REPORTS_SETUP.md` - Setup & features overview
- ✅ `QUICK_START_TESTING.md` - Quick reference
- ✅ `SETUP_COMPLETE.txt` - This setup summary

**Modified:**
- ✅ `testing/cli.py` - Auto-generates HTML on every test

---

## 🎨 Report Features

Each HTML report includes:

- 📊 **Summary Cards**: Total requests, success rate, mean latency, throughput
- 📈 **Interactive Charts**: Latency distribution & timeline
- 📋 **Detailed Tables**: All metrics and individual query results
- 🎯 **Test Configuration**: Mode, queries, workers, timestamps
- 💫 **Beautiful Design**: Gradient styling, responsive layout

---

## ⚙️ Environment Setup (One Time)

```bash
# AWS SSO Login
aws sso login --profile bt-regression-profile
export AWS_PROFILE=bt-regression-profile

# Virtual Environment (if needed)
python -m venv demo
source demo/bin/activate
pip install -r requirements.txt
```

---

## 📖 Reading Guide

Start with these in order:

1. **First Read**: `SETUP_COMPLETE.txt` - Overview of changes
2. **Quick Commands**: `QUICK_START_TESTING.md` - Common commands
3. **Need Help?**: `TESTING_GUIDE.md` - Complete documentation
4. **Deep Dive**: `HTML_REPORTS_SETUP.md` - Technical details

---

## 🔧 Test Runner Options

```bash
./run_tests_and_view.sh --help
```

Options:
- `--mode MODE` - Test mode (concurrent, sequential, rampup)
- `--queries N` - Number of queries (default: 50)
- `--workers N` - Concurrent workers (default: 5)
- `--name NAME` - Custom output name
- `--no-browser` - Don't auto-open HTML
- `--help` - Show all options

---

## 💡 Pro Tips

1. **Compare Results**: Run with different parameters, open `.html` files side-by-side
2. **Archive Reports**: Keep test outputs for historical comparison
3. **Use Descriptive Names**: `./run_tests_and_view.sh --name baseline_before_optimization`
4. **Automate Testing**: Integrate into CI/CD with JSON output
5. **Share Results**: Send `.html` files to stakeholders (self-contained, no dependencies)

---

## 🐛 Troubleshooting

### HTML Not Generated?
```bash
# Check if file was created
ls -lh test_results_*.html

# Try markdown format to debug
python -m testing.cli load --format markdown
```

### AWS Errors?
```bash
# Refresh credentials
aws sso login --profile bt-regression-profile

# Verify
aws sts get-caller-identity
```

### Can't Open Browser?
```bash
# Use --no-browser flag
./run_tests_and_view.sh --no-browser

# Open HTML manually
open test_results_*.html
```

See **TESTING_GUIDE.md** for more troubleshooting.

---

## ✨ Key Features

✅ **Automatic HTML generation** - No extra steps  
✅ **Browser-viewable reports** - Just open the HTML file  
✅ **Interactive charts** - Real-time visualization  
✅ **JSON alongside HTML** - Raw data for analysis  
✅ **Cross-platform** - Works on macOS, Linux, Windows  
✅ **Self-contained** - HTML works offline, no dependencies  
✅ **Easy comparison** - Run multiple tests, compare results  

---

## 🎓 Learning Path

1. **New to Testing?** → Read `QUICK_START_TESTING.md`
2. **Want Details?** → Read `TESTING_GUIDE.md`
3. **Understanding Setup?** → Read `HTML_REPORTS_SETUP.md`
4. **Advanced Usage?** → Check `TESTING_GUIDE.md` (Programmatic API section)

---

## 📞 Need Help?

1. Check the relevant `.md` file above
2. Look at **Troubleshooting** section in `TESTING_GUIDE.md`
3. Verify AWS credentials with: `aws sts get-caller-identity`
4. Check that environment is activated: `python -m testing.cli --help`

---

## 🚀 Next Steps

1. Read `SETUP_COMPLETE.txt` for overview
2. Run: `./run_tests_and_view.sh`
3. View the HTML report in browser
4. Try different parameters from `QUICK_START_TESTING.md`
5. Keep exploring!

---

**You're all set! Happy testing! 🎉**

```bash
./run_tests_and_view.sh
```
