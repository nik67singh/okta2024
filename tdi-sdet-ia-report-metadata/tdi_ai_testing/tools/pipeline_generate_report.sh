#!/bin/bash
################################################################################
# Pipeline Script: Generate Comprehensive Consolidated Test Report
#
# This script is designed to run in CI/CD pipelines.
# It generates a comprehensive HTML report from all integration test results.
#
# Exit codes:
#   0 - Success
#   1 - Report generation failed
#
# Usage:
#   ./pipeline_generate_report.sh
#
# Environment variables:
#   REPORT_OUTPUT_DIR - Optional. Override default output directory
################################################################################

set -e  # Exit immediately if a command exits with non-zero status
set -o pipefail  # Pipeline fails if any command fails

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
REPORT_SCRIPT="generate_comprehensive_consolidated_report.py"
DEFAULT_OUTPUT="${PROJECT_ROOT}/reports/comprehensive_consolidated_report.html"

echo "============================================================"
echo "  Comprehensive Consolidated Report Generator (Pipeline)"
echo "============================================================"
echo ""
echo "Script directory: ${SCRIPT_DIR}"
echo "Working directory: $(pwd)"
echo ""

# Check if Python is available
if ! command -v python &> /dev/null; then
    echo -e "${RED}❌ Error: Python is not installed or not in PATH${NC}"
    exit 1
fi

# Check if report generation script exists
if [ ! -f "${SCRIPT_DIR}/${REPORT_SCRIPT}" ]; then
    echo -e "${RED}❌ Error: Report generation script not found: ${REPORT_SCRIPT}${NC}"
    exit 1
fi

# Check if test results directory exists
RESULTS_DIR="${PROJECT_ROOT}/tdi_ai_testing/data/results"
if [ ! -d "${RESULTS_DIR}" ]; then
    echo -e "${YELLOW}⚠️  Warning: Test results directory not found: ${RESULTS_DIR}${NC}"
    echo -e "${YELLOW}    Tests may not have been run yet.${NC}"
fi

# Count test result files
TEST_COUNT=$(find "${RESULTS_DIR}" -name "test_*.json" 2>/dev/null | wc -l | tr -d ' ')
echo "Found ${TEST_COUNT} test result files"

if [ "${TEST_COUNT}" -eq "0" ]; then
    echo -e "${YELLOW}⚠️  Warning: No test results found. Report may be empty.${NC}"
fi

# Generate report
echo ""
echo "Generating comprehensive consolidated report..."
echo ""

if python "${SCRIPT_DIR}/${REPORT_SCRIPT}"; then
    echo ""
    echo "============================================================"
    echo -e "${GREEN}✅ Report Generated Successfully${NC}"
    echo "============================================================"

    # Check if output file exists and show stats
    OUTPUT_PATH="${DEFAULT_OUTPUT}"
    if [ -f "${OUTPUT_PATH}" ]; then
        FILE_SIZE=$(ls -lh "${OUTPUT_PATH}" | awk '{print $5}')
        LINE_COUNT=$(wc -l < "${OUTPUT_PATH}" | tr -d ' ')

        echo "Output file: ${OUTPUT_PATH}"
        echo "File size: ${FILE_SIZE}"
        echo "Lines: ${LINE_COUNT}"
        echo ""

        # Set environment variable for downstream pipeline steps
        echo "COMPREHENSIVE_REPORT_PATH=${OUTPUT_PATH}" >> "${GITHUB_ENV:-/dev/null}" 2>/dev/null || true
        echo "COMPREHENSIVE_REPORT_URL=file://$(cd "$(dirname "${OUTPUT_PATH}")" && pwd)/$(basename "${OUTPUT_PATH}")" >> "${GITHUB_ENV:-/dev/null}" 2>/dev/null || true

        echo "Report URL: file://$(cd "$(dirname "${OUTPUT_PATH}")" && pwd)/$(basename "${OUTPUT_PATH}")"
    else
        echo -e "${RED}❌ Warning: Output file not found at expected location${NC}"
    fi

    exit 0
else
    echo ""
    echo "============================================================"
    echo -e "${RED}❌ Report Generation Failed${NC}"
    echo "============================================================"
    exit 1
fi
