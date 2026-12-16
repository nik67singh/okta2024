#!/bin/bash

# ==============================================================================
# Run Workday Tests with Browser Visible (Headed Mode)
# ==============================================================================
# This script runs tests with PLAYWRIGHT_HEADLESS=0 so you can see the browser
# actions in real-time. Useful for debugging and visual verification.
# ==============================================================================

set -e

echo "================================================================"
echo "  🧪  Workday Test Suite - Browser Visible Mode"
echo "================================================================"
echo ""

# Set environment variables
export AWS_PROFILE=okta-bt-ia-devprod-cicd
export AWS_DEFAULT_REGION=us-west-2
export TEST_ENV=uat
export PLAYWRIGHT_HEADLESS=0  # Show browser

# Verify AWS credentials
echo "✓ Checking AWS credentials..."
aws sts get-caller-identity > /dev/null 2>&1 || {
    echo "❌ AWS credentials not valid. Please run: source scripts/aws_login.sh"
    exit 1
}
echo "✓ AWS credentials valid"
echo ""

# Navigate to project root
cd "$(dirname "$0")/../../.."

# Create reports directory
mkdir -p reports/workday_tests
mkdir -p reports/screenshots/workday_probes

echo "================================================================"
echo "  🌐 Browser Mode: VISIBLE"
echo "================================================================"
echo ""
echo "You will see the browser open and perform actions."
echo "This is useful for:"
echo "  • Visual verification of bot behavior"
echo "  • Debugging test failures"
echo "  • Understanding test flow"
echo "  • Demonstrating test execution"
echo ""

# Parse command-line arguments
TEST_FILTER=""
if [ $# -gt 0 ]; then
    TEST_FILTER="-k $1"
    echo "Running filtered tests: $1"
else
    echo "Running ALL tests (34 test cases)"
fi
echo ""

# Prompt user
read -p "Press Enter to start (browser will open)..."
echo ""

# Run tests with browser visible
echo "================================================================"
echo "  🚀 Starting Tests with Browser Visible..."
echo "================================================================"
echo ""

pytest bot_tests/okta_one/workday_tests/test_workday_probes.py \
    $TEST_FILTER \
    -v \
    -s \
    --tb=short \
    --html=reports/workday_tests/test_report_headed_$(date +%Y%m%d_%H%M%S).html \
    --self-contained-html

EXIT_CODE=$?

echo ""
echo "================================================================"
echo "  📊 Test Execution Complete"
echo "================================================================"
echo ""

if [ $EXIT_CODE -eq 0 ]; then
    echo "✅ Tests passed!"
else
    echo "❌ Some tests failed. Check output above."
fi

echo ""
echo "Screenshots saved to: reports/screenshots/workday_probes/"
echo ""

exit $EXIT_CODE
