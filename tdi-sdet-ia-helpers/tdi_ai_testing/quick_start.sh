#!/bin/bash

# React Agent Testing Framework - Quick Start
# This script helps you get started with testing

set -e

echo "======================================================================"
echo "🧪 React Agent Testing Framework - Quick Start"
echo "======================================================================"
echo ""

# Check if we're in the right directory
if [ ! -f "graph.py" ]; then
    echo "❌ Error: Please run this script from the react_agent directory"
    exit 1
fi

# Check for virtual environment
if [ ! -d "venv" ]; then
    echo "⚠️  Virtual environment not found at ./venv"
    echo "   Creating virtual environment..."
    python3 -m venv venv
fi

echo "✓ Activating virtual environment..."
source venv/bin/activate

# Install dependencies from pinned requirements file
echo "✓ Installing pinned dependencies from requirements.txt..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
pip install -q -r "$SCRIPT_DIR/requirements.txt" 2>/dev/null || true

# Check AWS profile
if [ -z "$AWS_PROFILE" ]; then
    echo ""
    echo "⚠️  AWS_PROFILE not set!"
    echo "   Set it with: export AWS_PROFILE=your-profile"
    echo ""
    read -p "Enter AWS profile name (or press Enter to skip): " profile
    if [ ! -z "$profile" ]; then
        export AWS_PROFILE=$profile
        echo "   AWS_PROFILE set to: $profile"
    fi
fi

echo ""
echo "======================================================================"
echo "📋 Available Testing Options"
echo "======================================================================"
echo ""
echo "1. Quick Load Test (10 queries, 5 workers)"
echo "   python -m tdi_ai_testing.cli load"
echo ""
echo "2. Custom Load Test"
echo "   python -m tdi_ai_testing.cli load --num-queries 20 --workers 10 --mode concurrent"
echo ""
echo "3. Ramp-up Stress Test"
echo "   python -m tdi_ai_testing.cli load --mode rampup --num-queries 100 --workers 30"
echo ""
echo "4. Run All Test Dimensions (when implemented)"
echo "   python -m tdi_ai_testing.cli all --num-queries 20"
echo ""
echo "5. Save Results to File"
echo "   python -m tdi_ai_testing.cli load --output results.json --format json"
echo ""
echo "======================================================================"
echo "📚 Test Cases"
echo "======================================================================"
echo ""
echo "Run test cases:"
echo "  python tdi_ai_testing/performance/load_quick_test.py"
echo "  python tdi_ai_testing/performance/load_custom_config.py"
echo "  python tdi_ai_testing/performance/load_mode_comparison.py"
echo ""
echo "======================================================================"
echo ""

read -p "Run a quick load test now? (y/n): " run_test

if [ "$run_test" = "y" ] || [ "$run_test" = "Y" ]; then
    echo ""
    echo "🚀 Running quick load test..."
    echo ""
    python -m tdi_ai_testing.cli load --num-queries 10 --workers 5
else
    echo ""
    echo "✅ Setup complete! Use the commands above to start testing."
fi

echo ""
echo "======================================================================"
echo "For more information, see: testing/README.md"
echo "======================================================================"
