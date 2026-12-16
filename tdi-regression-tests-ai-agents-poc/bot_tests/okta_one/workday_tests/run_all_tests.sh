#!/bin/bash

# ==============================================================================
# Run All Workday Test Cases in UAT Environment
# ==============================================================================

set -e

echo "================================================================"
echo "  🧪  Workday Test Suite - UAT Environment"
echo "================================================================"
echo ""

# Set environment variables
export AWS_PROFILE=okta-bt-ia-devprod-cicd
export AWS_DEFAULT_REGION=us-west-2
export TEST_ENV=uat
export PLAYWRIGHT_HEADLESS=1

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
echo "  📊 Test Execution Plan"
echo "================================================================"
echo ""
echo "Environment: UAT (https://one.uat.atko.ai/)"
echo "Total Tests: 34 test cases"
echo "Categories:"
echo "  • Payroll (3 tests)"
echo "  • Time Off - Balance (3 tests)"
echo "  • Time Off - Requests (3 tests)"
echo "  • Time Off - Adjustments (2 tests)"
echo "  • Expenses (3 tests)"
echo "  • Employment (2 tests)"
echo "  • Profile Updates (3 tests)"
echo "  • Edge Cases (5 tests) - Critical"
echo "  • End-to-End Flows (3 tests)"
echo "  • Ambiguity Handling (2 tests)"
echo "  • Error Handling (2 tests) - Critical"
echo "  • Performance (1 test)"
echo "  • Security (2 tests) - Critical"
echo ""
echo "Estimated Duration: 30-45 minutes"
echo ""
read -p "Press Enter to start test execution..."
echo ""

# Run all tests
echo "================================================================"
echo "  🚀 Starting Test Execution..."
echo "================================================================"
echo ""

# Record start time
START_TIME=$(date +%s)

# Run tests with detailed output
pytest bot_tests/okta_one/workday_tests/test_workday_probes.py \
    -v \
    -s \
    --tb=short \
    --html=reports/workday_tests/test_report_$(date +%Y%m%d_%H%M%S).html \
    --self-contained-html \
    --junitxml=reports/workday_tests/junit_$(date +%Y%m%d_%H%M%S).xml \
    2>&1 | tee reports/workday_tests/test_output_$(date +%Y%m%d_%H%M%S).log

# Capture exit code
EXIT_CODE=${PIPESTATUS[0]}

# Record end time
END_TIME=$(date +%s)
DURATION=$((END_TIME - START_TIME))
MINUTES=$((DURATION / 60))
SECONDS=$((DURATION % 60))

echo ""
echo "================================================================"
echo "  📊 Test Execution Complete"
echo "================================================================"
echo ""
echo "Duration: ${MINUTES}m ${SECONDS}s"
echo "Exit Code: $EXIT_CODE"
echo ""

if [ $EXIT_CODE -eq 0 ]; then
    echo "✅ All tests passed!"
else
    echo "❌ Some tests failed. Review the report for details."
fi

echo ""
echo "Reports generated:"
echo "  • HTML: reports/workday_tests/"
echo "  • Screenshots: reports/screenshots/workday_probes/"
echo "  • Logs: reports/workday_tests/"
echo ""

exit $EXIT_CODE
