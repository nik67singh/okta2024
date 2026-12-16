#!/usr/bin/env python3
"""
CLI tool for comparing multiple test results.

Generates comparison charts from multiple JSON test result files.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from tdi_ai_testing.utils.chart_generator import generate_comparison_chart


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Compare multiple test results",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Compare two test runs
    python -m tdi_ai_testing.tools.compare_tests results/test1.json results/test2.json

  # Compare multiple runs with custom output
    python -m tdi_ai_testing.tools.compare_tests results/*.json --output comparison.html
        """,
    )

    parser.add_argument("files", nargs="+", help="JSON result files to compare")
    parser.add_argument("--output", default="comparison.html", help="Output HTML file path")
    args = parser.parse_args()

    for file_path in args.files:
        if not Path(file_path).exists():
            print(f"❌ Error: File not found: {file_path}")
            return 1

    if len(args.files) < 2:
        print("❌ Error: At least 2 result files required for comparison")
        return 1

    print("=" * 60)
    print("📊 GENERATING TEST COMPARISON")
    print("=" * 60)
    print(f"Comparing {len(args.files)} test results...")

    for index, file_path in enumerate(args.files, 1):
        print(f"  {index}. {file_path}")

    print()

    try:
        output_path = generate_comparison_chart(args.files, args.output)
        print(f"✅ Comparison chart generated: {output_path}")
        print()
        print(f"Open in browser: file://{Path(output_path).absolute()}")
        return 0
    except Exception as error:
        print(f"❌ Error: {error}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
