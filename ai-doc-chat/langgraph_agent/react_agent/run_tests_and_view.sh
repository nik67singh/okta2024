#!/bin/bash

# Test Runner with Automatic HTML Report Viewer
# This script runs tests and automatically opens the HTML report in the browser

set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Default values
TEST_MODE="load"
NUM_QUERIES=50
WORKERS=5
OPEN_BROWSER=true
TEST_NAME=""

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --mode)
            TEST_MODE="$2"
            shift 2
            ;;
        --queries)
            NUM_QUERIES="$2"
            shift 2
            ;;
        --workers)
            WORKERS="$2"
            shift 2
            ;;
        --no-browser)
            OPEN_BROWSER=false
            shift
            ;;
        --name)
            TEST_NAME="$2"
            shift 2
            ;;
        --help)
            echo "Usage: $0 [options]"
            echo ""
            echo "Options:"
            echo "  --mode MODE          Test mode: concurrent, sequential, rampup, sustained (default: load)"
            echo "  --queries N          Number of queries to run (default: 50)"
            echo "  --workers N          Number of concurrent workers (default: 5)"
            echo "  --name NAME          Custom name for test results (optional)"
            echo "  --no-browser         Don't automatically open HTML report in browser"
            echo "  --help              Show this help message"
            echo ""
            echo "Examples:"
            echo "  $0 --queries 100 --workers 10"
            echo "  $0 --mode concurrent --queries 50 --workers 5"
            echo "  $0 --queries 150 --workers 10 --name my_sustained_test"
            exit 0
            ;;
        *)
            echo -e "${RED}Unknown option: $1${NC}"
            exit 1
            ;;
    esac
done

# Activate virtual environment if it exists
if [ -d "demo/bin/activate" ]; then
    echo -e "${BLUE}Activating Python environment...${NC}"
    source demo/bin/activate
fi

# Set test name if not provided
if [ -z "$TEST_NAME" ]; then
    TEST_NAME="test_$(date +%Y%m%d_%H%M%S)"
fi

echo ""
echo -e "${BLUE}════════════════════════════════════════════════════════════${NC}"
echo -e "${BLUE}🧪 Running ${TEST_MODE} test with auto-generated HTML report${NC}"
echo -e "${BLUE}════════════════════════════════════════════════════════════${NC}"
echo ""
echo -e "Configuration:"
echo -e "  Mode: ${YELLOW}${TEST_MODE}${NC}"
echo -e "  Queries: ${YELLOW}${NUM_QUERIES}${NC}"
echo -e "  Workers: ${YELLOW}${WORKERS}${NC}"
echo -e "  Output Name: ${YELLOW}${TEST_NAME}${NC}"
echo ""

# Run the test
echo -e "${BLUE}Running test...${NC}"
python -m testing.cli load --mode "${TEST_MODE}" --num-queries "${NUM_QUERIES}" --workers "${WORKERS}" --output "${TEST_NAME}.json"

# Check if HTML report was generated
HTML_FILE="${TEST_NAME}.html"
if [ -f "$HTML_FILE" ]; then
    echo ""
    echo -e "${GREEN}✅ Test completed successfully!${NC}"
    echo -e "${GREEN}✅ HTML report generated: ${HTML_FILE}${NC}"
    echo ""
    
    # Open in browser if requested
    if [ "$OPEN_BROWSER" = true ]; then
        echo -e "${BLUE}Opening HTML report in browser...${NC}"
        # Determine the right command based on OS
        if command -v open &> /dev/null; then
            # macOS
            open "$HTML_FILE"
        elif command -v xdg-open &> /dev/null; then
            # Linux
            xdg-open "$HTML_FILE"
        elif command -v start &> /dev/null; then
            # Windows (Git Bash)
            start "$HTML_FILE"
        else
            echo -e "${YELLOW}Could not automatically open browser. Open manually: file://$(pwd)/${HTML_FILE}${NC}"
        fi
    else
        echo -e "${YELLOW}To view results, open: file://$(pwd)/${HTML_FILE}${NC}"
    fi
    
    echo ""
    echo -e "${GREEN}Report files:${NC}"
    echo -e "  JSON: ${YELLOW}${TEST_NAME}.json${NC}"
    echo -e "  HTML: ${YELLOW}${HTML_FILE}${NC}"
    echo ""
else
    echo -e "${RED}❌ HTML report was not generated${NC}"
    exit 1
fi

echo -e "${BLUE}════════════════════════════════════════════════════════════${NC}"
